"""Single-writer, offline paper account. No exchange or network order adapter."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from types import TracebackType
from typing import Self

from src.backtest.engine import SessionEngine, result
from src.backtest.result import Result
from src.execution.charges import CostBook, Schedule
from src.execution.exchange import Config
from src.execution.orders import Order
from src.portfolio.ledger import Balance
from src.risk.gateway import DEFAULT_LIMITS, Limits
from src.strategy.interface import BuyAndHold, MovingAverage

from .feed import Frame, ReplayFeed
from .recovery import Account, require
from .store import Head, IntegrityError, Store, canonical, digest


class PaperBroker:
    def __init__(
        self,
        path: Path | str,
        run_id: str,
        feed: ReplayFeed,
        strategy: BuyAndHold | MovingAverage,
        config: Config,
        *,
        limits: Limits = DEFAULT_LIMITS,
        charges: Schedule | None = None,
        dataset: str = "",
        create: bool = True,
        code_digest: str = "",
    ) -> None:
        if type(strategy) not in (BuyAndHold, MovingAverage):
            raise ValueError("paper recovery requires a supported stateless strategy")
        if charges and (config.buy_fee or config.sell_fee):
            raise ValueError("cannot combine fee models")
        self.feed, self.strategy, self.config = feed, strategy, config
        self.limits, self.charges, self.dataset = limits, charges, dataset
        manifest = canonical(
            dict(
                schema=1,
                code_digest=code_digest,
                policy="daily-paper-v1",
                dataset=dataset,
                frames=digest(canonical([asdict(f) for f in feed])),
                strategy=type(strategy).__name__,
                parameters=asdict(strategy),
                config=asdict(config),
                limits=asdict(limits),
                charges=asdict(charges) if charges else None,
            )
        )
        self.store = Store(path, run_id, manifest)
        self._ready = False
        try:
            self._account, self._head = self._recover(create)
            self._ready = True
        except BaseException:
            self.close()
            raise

    def _recover(self, create: bool = False) -> tuple[Account, Head]:
        costs = CostBook(self.charges, 1) if self.charges else None
        a = Account(SessionEngine(self.strategy, self.config, costs, self.limits), self.feed)
        history = self.store.read(a.projection(), a.engine.book.journal.entries, create)
        a.recover(history)
        return a, history.head

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, typ: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()

    def close(self) -> None:
        self._ready = False
        self.store.engine.dispose()

    @property
    def account(self) -> Account:
        if not self._ready:
            raise IntegrityError("account unavailable, reopen and reconcile")
        return self._account

    @property
    def cursor(self) -> int:
        return self.account.cursor

    @property
    def balance(self) -> Balance:
        return self.account.balance

    @property
    def open_orders(self) -> tuple[Order, ...]:
        return tuple(self.account.engine.active.values())

    @property
    def halt(self) -> str:
        return self.account.engine.gateway.halt

    @property
    def fresh(self) -> bool:
        return self.account.engine.gateway.fresh

    @property
    def connected(self) -> bool:
        return self.account.engine.gateway.connected

    def result(self) -> Result:
        return result(self.account.engine, self.dataset)

    def reconcile(self) -> None:
        a = self.account
        self._ready = False
        rebuilt, head = self._recover()
        require(
            head == self._head
            and rebuilt.projection() == a.projection()
            and result(rebuilt.engine).encode() == result(a.engine).encode(),
            "in-memory state diverged",
        )
        self._account = rebuilt
        self._ready = True

    @contextmanager
    def _transaction(self) -> Iterator[Account]:
        a = self.account
        e = a.engine
        start, n, m = len(e.events), len(e.fills), len(e.book.journal.entries)
        # Any exception, including an ambiguous COMMIT, poisons this handle.
        self._ready = False
        yield a
        payload = canonical([asdict(ev) for ev in e.events[start:]])
        self._head = self.store.append(
            self._head, payload, a.projection(), e.fills[n:], e.book.journal.entries[m:]
        )
        self._ready = True

    def _time(self, requested: datetime | None) -> datetime:
        now = self.account.engine.at
        if requested is None:
            return now
        if requested.utcoffset() is None or requested < now:
            raise ValueError("expected a nondecreasing aware clock")
        return requested.astimezone(UTC)

    def _block(self, reason: str) -> bool:
        with self._transaction() as a:
            a.command(reason, "", a.engine.at, None)
        return False

    def control(self, kind: str, command_id: str, at: datetime | None = None) -> bool:
        if (
            kind not in {"tick", "disconnect", "reconnect", "kill", "reset"}
            or not command_id.strip()
        ):
            raise ValueError("invalid command")
        if kind == "tick" and at is None:
            raise ValueError("tick requires an instant")
        if kind in {"kill", "disconnect"}:
            if not self._ready:
                raise IntegrityError("reopen account first")
            try:
                with self.store.exclusive():
                    self._account, self._head = self._recover()
                    return self._control(kind, command_id, at)
            except BaseException:
                self._ready = False
                raise
        return self._control(kind, command_id, at)

    def _control(self, kind: str, command_id: str, at: datetime | None) -> bool:
        prior = self.account.commands.get(command_id)
        if prior is not None:
            return False if prior == (kind, at) else self._block("CONFLICT")
        when = self._time(at)
        if kind == "reset":
            self.reconcile()
        with self._transaction() as a:
            return a.command(kind, command_id, when, at)

    def send(self, frame: Frame, *, received: datetime | None = None) -> bool:
        if not self.connected or self.halt == "CONFLICT":
            return False
        idx = frame.index
        if (
            type(idx) is not int
            or not 0 <= idx < len(self.feed)
            or canonical(asdict(frame)) != canonical(asdict(self.feed[idx]))
        ):
            return self._block("CONFLICT")
        if idx < self.cursor:
            return False
        if idx > self.cursor:
            return self._block("GAP")
        frame = self.feed[idx]
        instant = self._time(received or max(frame.at, self.account.engine.at))
        if instant < frame.at:
            raise ValueError("unpublished frame")
        with self._transaction() as a:
            a.engine.session_batch(idx, list(frame.bars), list(frame.actions), instant)
        return True

    def replay(self, count: int | None = None) -> None:
        if count is not None and (type(count) is not int or count < 0):
            raise ValueError("invalid session count")
        end = len(self.feed) if count is None else min(self.cursor + count, len(self.feed))
        while self.cursor < end and not self.halt:
            if not self.send(self.feed[self.cursor]):
                break
