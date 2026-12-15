"""Reduce committed facts without strategy calls or exchange simulation."""

import json
from dataclasses import asdict
from datetime import date, datetime, timedelta
from typing import Any

from src.backtest.engine import SessionEngine
from src.events.queue import Event, Phase, Queue
from src.execution.orders import Fill, Order, State
from src.portfolio.ledger import Balance

from .feed import ReplayFeed
from .store import History, IntegrityError, canonical, entries, trade_rows


def require(condition: bool, message: str) -> None:
    if not condition:
        raise IntegrityError(message)


class Account:
    def __init__(self, engine: SessionEngine, feed: ReplayFeed) -> None:
        self.engine, self.feed = engine, feed
        self.commands: dict[str, tuple[str, datetime | None]] = {}
        engine.at = feed[0].at
        engine.session = feed[0].bars[0].session
        engine.bars = {}
        engine.queue = Queue()

    @property
    def cursor(self) -> int:
        return len(self.engine.curve)

    @property
    def balance(self) -> Balance:
        return self.engine.book.snapshot(self.engine.marks())

    def projection(self) -> str:
        e = self.engine
        g = e.gateway
        return canonical(
            dict(
                cursor=self.cursor,
                clock=e.at,
                seq=len(e.events),
                balance=asdict(self.balance),
                orders=[asdict(o) for o in e.orders.values()],
                active=sorted(o.order_id for o in e.active.values()),
                halt=g.halt,
                connected=g.connected,
                fresh=g.fresh,
                breach=g.breach,
                last_fresh_equity=e.last_fresh_equity,
                commands=self.commands,
                attempts=list(g.attempts),
                seen=sorted(g.seen),
            )
        )

    def command(self, kind: str, key: str, at: datetime, requested: datetime | None) -> bool:
        e = self.engine
        g = e.gateway
        e.at = at
        e.queue = Queue()
        if key:
            self.commands[key] = (kind, requested)
        # Once the last frame is delivered there is no next-session deadline.
        deadline_frame = self.feed[min(self.cursor, len(self.feed) - 1)]
        if at > deadline_frame.at + timedelta(seconds=g.limits.max_lag_seconds):
            g.fresh = False
            g.stop("STALE")
        accepted = True
        if kind == "disconnect":
            g.connected = g.fresh = False
            g.stop("DISCONNECTED")
        elif kind == "reconnect":
            if not g.connected:
                g.fresh = False
            g.connected = True
        elif kind == "reset":
            accepted = bool(
                g.halt and g.halt != "CONFLICT" and g.fresh and g.connected and not g.breach
            )
            if accepted:
                g.halt = ""
        elif kind in {"GAP", "CONFLICT"}:
            g.fresh = False
            g.stop(kind)
        elif kind == "kill":
            g.stop("KILL")
        elif kind != "tick":
            raise ValueError("unknown control")
        e.emit(
            "CONTROL",
            action=kind,
            command_id=key,
            requested=requested,
            accepted=accepted,
            halt=g.halt,
            connected=g.connected,
            fresh=g.fresh,
        )
        if g.halt:
            e.cancel_all()
        return accepted

    def recover(self, history: History) -> None:
        for payload in history.payloads:
            raw = json.loads(payload)
            e = self.engine
            start = len(e.events)
            at = datetime.fromisoformat(raw[0]["at"])
            require(at >= e.at, "virtual clock regressed")
            if raw[0]["kind"] == "CONTROL":
                data = raw[0]["data"]
                requested = data["requested"]
                self.command(
                    data["action"],
                    data["command_id"],
                    at,
                    datetime.fromisoformat(requested) if requested else None,
                )
            else:
                self._session(raw, at)
            require(canonical([asdict(x) for x in e.events[start:]]) == payload, "event mismatch")
        require(self.projection() == history.head.projection, "account checkpoint mismatch")
        require(trade_rows(self.engine.fills) == history.trades, "fill mismatch")
        require(entries(self.engine.book.journal.entries) == history.journal, "posting mismatch")

    def _session(self, rows: list[dict[str, Any]], at: datetime) -> None:
        e = self.engine
        frame = self.feed[self.cursor]
        e.step, e.at, e.session = self.cursor, at, frame.bars[0].session
        e.cutoffs.append(at)
        e.bars = {b.instrument_id: b for b in frame.bars}
        e.queue = Queue()
        e.start()
        for a in frame.actions:
            e.queue.phase = Phase.ACTION
            e.action(a)
        e.queue.phase = Phase.MARKET
        for b in frame.bars:
            e.publish(b)
        # start, actions and market have deterministic prefixes. Rebuild and
        # compare those as well as the recorded economic events below.
        first = rows[0]["seq"]
        require(first > 0 and rows[0]["kind"] == "CLOCK", "missing session boundary")
        for r in rows[len(e.events) - first + 1 :]:
            ev = Event(
                r["seq"],
                date.fromisoformat(r["session"]),
                datetime.fromisoformat(r["at"]),
                Phase(r["phase"]),
                r["kind"],
                r["instrument_id"],
                r["data"],
            )
            require(
                ev.seq == len(e.events) + 1 and ev.session == e.session and ev.at == at,
                "invalid event sequence",
            )
            e.queue.phase = ev.phase
            self._fact(ev, r["data"])
        e.curve.append(self.balance)

    def _fact(self, ev: Event, d: dict[str, Any]) -> None:
        e = self.engine
        i = ev.instrument_id
        if ev.kind == "ORDER":
            order = Order(
                **{
                    k: v
                    for k, v in d.items()
                    if k not in {"remaining", "cancelled", "rejected", "state"}
                },
                state=State(d["state"]),
            )
            if order.state == State.CANCELLED:
                e.book.release(order.order_id)
            e.record(order)
            return
        if ev.kind == "RISK":
            reason = e.gateway.review(
                e.orders[d["order_id"]], e.book, e.cfg, e.at, d["budget"], e.bars[i].close
            )
            require(reason == d["reason"] and e.book.available == d["available"], "risk mismatch")
        elif ev.kind == "FILL":
            f = Fill(**d["fill"])
            if e.costs:
                charges = e.costs.charge(e.session, i, f.side, f.qty * f.price)
                require(
                    e.events[-1].kind == "CHARGES"
                    and charges == e.events[-1].data["components"]
                    and sum(charges.values()) == f.fee
                    and e.book.fund_fee(f.order_id, f.fee),
                    "charge mismatch",
                )
            require(e.book.post(f), "duplicate committed fill")
            e.fills.append(f)
        elif ev.kind in {"LEDGER", "MARK"}:
            balance = self.balance
            require(asdict(balance) == d["balance"], "ledger mismatch")
            if ev.kind == "MARK":
                e.check_loss(balance.equity)
        elif ev.kind == "HALT":
            e.gateway.stop(d["reason"])
        elif ev.kind not in {"SIGNAL", "CHARGES"}:
            raise IntegrityError("unknown event")
        e.events.append(ev)
