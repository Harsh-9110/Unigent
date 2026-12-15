"""Offline engine for validated daily data. No API or broker dependencies."""

from collections import defaultdict, deque
from dataclasses import asdict, is_dataclass, replace
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_EVEN, Context, localcontext
from functools import partial
from itertools import groupby
from types import MappingProxyType

from src.data.records import Action, Bar, Market
from src.data.signals import decimal_price, exact_history
from src.events.queue import Event, Phase, Queue
from src.execution.charges import CostBook, Schedule
from src.execution.exchange import Config, match, protection
from src.execution.orders import Fill, Order, Side, State
from src.portfolio.ledger import Balance, Ledger
from src.risk.gateway import DEFAULT_LIMITS, Gateway, Limits
from src.strategy.interface import Strategy, View

from .result import Result


class SessionEngine:
    def __init__(
        self, strategy: Strategy, cfg: Config, costs: CostBook | None, limits: Limits
    ) -> None:
        self.gateway = Gateway(limits)
        self.last_fresh_equity = cfg.cash
        self.costs = costs
        self.cfg = cfg
        self.strategy = strategy
        self.book = Ledger(cfg.cash)
        self.events: list[Event] = []
        self.orders: dict[str, Order] = {}
        self.active: dict[str, Order] = {}
        self.fills: list[Fill] = []
        self.curve: list[Balance] = []
        lookback = getattr(strategy, "lookback", None)
        if lookback is not None and (type(lookback) is not int or lookback < 1):
            raise ValueError("lookback must be positive")
        self.history: dict[str, deque[Bar]] = defaultdict(lambda: deque(maxlen=lookback))
        self.actions: dict[str, list[Action]] = defaultdict(list)
        self.cutoffs: list[datetime] = []
        self.at: datetime
        self.session: date
        self.step: int
        self.queue: Queue
        self.bars: dict[str, Bar]

    def emit(self, kind: str, i: str = "", **data: object) -> None:
        self.events.append(
            Event(len(self.events) + 1, self.session, self.at, self.queue.phase, kind, i, data)
        )

    def record(self, o: Order) -> None:
        self.orders[o.order_id] = o
        if o.state in (State.ACK, State.PARTIAL):
            self.active[o.instrument_id] = o
        elif o.state != State.NEW:
            self.active.pop(o.instrument_id, None)
        self.emit(
            "ORDER",
            o.instrument_id,
            **asdict(o),
            remaining=o.remaining,
            cancelled=o.cancelled,
            rejected=o.rejected,
        )

    def cancel(self, o: Order, reason: str) -> None:
        self.book.release(o.order_id)
        self.record(o.move(State.CANCELLED, reason=reason))

    def cancel_all(self) -> None:
        for o in list(self.active.values()):
            self.cancel(o, self.gateway.halt)

    def start(self) -> None:
        self.emit("CLOCK", step=self.step)
        b = next(iter(self.bars.values()))
        self.gateway.observe(b.close_at, b.available_at, self.at)
        if not self.gateway.fresh:
            self.emit("HALT", reason="STALE")
            self.cancel_all()
        self.book.settle()
        self.emit("SETTLEMENT", cash=self.book.cash)

    def action(self, a: Action) -> None:
        i = a.instrument_id
        if i not in self.bars or a.known_at.tzinfo is None or a.known_at > self.at:
            raise ValueError("unknown corporate action terms")
        if a.kind in ("SPLIT", "BONUS") and i in self.active:
            self.cancel(self.active[i], "UNIT_CHANGE")
        self.book.apply(a)
        self.actions[i].append(a)
        self.emit(
            "ACTION",
            i,
            action=asdict(a),
            shares=self.book.position(i),
            dividend_due=self.book.dividend_due,
        )

    def publish(self, b: Bar) -> None:
        self.history[b.instrument_id].append(b)
        self.emit("MARKET", b.instrument_id, bar=asdict(b))

    def execute(self, i: str) -> None:
        o = self.active.get(i)
        if self.gateway.halt or o is None or self.step < o.eligible:
            return
        b = self.bars[i]
        if self.cutoffs[o.submitted] >= b.close_at:
            self.cancel(o, "MISSED_CUTOFF")
            return
        outcome = match(o, b, self.step, self.cfg)
        if isinstance(outcome, str):
            self.cancel(o, outcome)
        elif outcome.qty * outcome.price > self.gateway.limits.max_order_paise:
            self.cancel(o, "MAX_ORDER")
        else:
            self.queue.add(Phase.FILL, i, partial(self.fill, o, outcome))

    def marks(self) -> dict[str, int]:
        return {i: b.close for i, b in self.bars.items()}

    def fill(self, o: Order, f: Fill) -> None:
        if self.costs:
            components = self.costs.charge(self.session, o.instrument_id, o.side, f.qty * f.price)
            f = replace(f, fee=sum(components.values()))
            if not self.book.fund_fee(o.order_id, f.fee):
                self.cancel(o, "FEE_CASH")
                return
            self.emit("CHARGES", o.instrument_id, fill_id=f.fill_id, components=components)
        state = State.FILLED if f.qty == o.remaining else State.PARTIAL
        changed = o.move(state, qty=f.qty)
        if not self.book.post(f):
            raise ValueError("unexpected repeated fill")
        self.fills.append(f)
        self.emit(
            "FILL", o.instrument_id, fill=asdict(f), reference=self.bars[o.instrument_id].close
        )
        self.record(changed)
        if changed.remaining:
            self.cancel(changed, "EXPIRY")
        self.emit(
            "LEDGER",
            o.instrument_id,
            fill_id=f.fill_id,
            balance=asdict(self.book.snapshot(self.marks())),
        )

    def check_loss(self, equity: int) -> bool:
        if not self.gateway.fresh:
            return False
        breached = self.gateway.mark(self.last_fresh_equity, equity)
        self.last_fresh_equity = equity
        return breached

    def decide(self) -> None:
        marks = self.marks()
        balance = self.book.snapshot(marks)
        self.emit("MARK", balance=asdict(balance))
        if self.check_loss(balance.equity):
            self.emit("HALT", reason="DAILY_LOSS")
            self.cancel_all()
        if self.gateway.halt:
            return
        # Construct an immutable view from the already dispatched prefix only.
        exact = {
            i: tuple(
                exact_history(
                    Market(tuple(self.history[i]), tuple(self.actions[i])), i, self.at
                ).values()
            )
            for i in self.bars
        }
        window = {i: tuple(map(decimal_price, h)) for i, h in exact.items()}
        view = View(
            self.step,
            self.session,
            self.at,
            MappingProxyType(window),
            MappingProxyType(marks),
            MappingProxyType(balance.positions.copy()),
            balance.available,
            MappingProxyType(exact),
        )
        with localcontext(Context(prec=38, rounding=ROUND_HALF_EVEN)):
            targets = dict(self.strategy.on_close(view))
        if not targets.keys() <= marks.keys():
            raise ValueError("strategy requested unavailable instrument")
        for i in sorted(targets):
            target = targets[i]
            if type(target) is not int:
                raise ValueError("target must be integer shares")
            self.queue.add(Phase.SIGNAL, i, partial(self.signal, i, target))

    def signal(self, i: str, target: int) -> None:
        self.emit("SIGNAL", i, target=target)
        self.queue.add(Phase.ORDER, i, partial(self.submit, i, target, len(self.events)))

    def submit(self, i: str, target: int, signal_seq: int) -> None:
        delta = target - self.book.position(i)
        pending = self.active.get(i)
        if pending:
            if delta == (pending.remaining if pending.side == "BUY" else -pending.remaining):
                return
            self.cancel(pending, "REPLACED")
        if not delta:
            return
        side: Side = "BUY" if delta > 0 else "SELL"
        limit = protection(self.bars[i].close, side, self.cfg)
        if limit <= 0:
            raise ValueError("no valid price inside protection band")
        o = Order(
            f"O{signal_seq}", i, side, abs(delta), limit, self.step, self.step + 1 + self.cfg.delay
        )
        self.record(o)
        budget = None
        if self.costs:
            upper = protection(self.bars[i].close, "BUY", self.cfg)
            budget = self.costs.budget(o.side, upper * o.qty)
        reason = self.gateway.review(o, self.book, self.cfg, self.at, budget, self.bars[i].close)
        self.emit(
            "RISK",
            i,
            order_id=o.order_id,
            signal_seq=signal_seq,
            budget=budget,
            reason=reason,
            available=self.book.available,
        )
        self.record(o.move(State.REJECTED, reason=reason) if reason else o.move(State.ACK))

    def session_batch(
        self, step: int, batch: list[Bar], actions: list[Action], received: datetime | None = None
    ) -> None:
        first = batch[0]
        if self.costs:
            self.costs.rules.period(first.session)
        if any(
            b.available_at.tzinfo is None
            or b.close_at.tzinfo is None
            or b.available_at != first.available_at
            or b.close_at != first.close_at
            or b.available_at < b.close_at
            or type(b.volume) is not int
            or b.volume < 0
            or type(b.close) is not int
            or b.close <= 0
            for b in batch
        ):
            raise ValueError("invalid session batch")
        at = received or first.available_at
        if at.utcoffset() is None or at < first.available_at:
            raise ValueError("receipt before availability")
        at = at.astimezone(UTC)
        if step and (
            at < self.at or first.available_at <= next(iter(self.bars.values())).available_at
        ):
            raise ValueError("nonmonotonic availability")
        self.step, self.at, self.session = step, at, first.session
        self.cutoffs.append(at)
        self.bars = {b.instrument_id: b for b in batch}
        if len(self.bars) != len(batch):
            raise ValueError("duplicate session bar")
        if set(self.active) - self.bars.keys() or (
            step and self.curve[-1].positions.keys() - self.bars.keys()
        ):
            raise ValueError("missing session for held or pending instrument")
        self.queue = Queue()
        self.queue.add(Phase.CLOCK, "", self.start)
        for a in actions:
            self.queue.add(Phase.ACTION, a.instrument_id, partial(self.action, a))
        for i, b in self.bars.items():
            self.queue.add(Phase.MARKET, i, partial(self.publish, b))
            self.queue.add(Phase.MATCH, i, partial(self.execute, i))
        self.queue.add(Phase.MARK, "", self.decide)
        self.queue.drain()
        self.curve.append(self.book.snapshot(self.marks()))


def run(
    market: Market,
    strategy: Strategy,
    cfg: Config,
    *,
    dataset: str = "",
    charges: Schedule | None = None,
    multiple: int = 1,
    warmup: Market | None = None,
    limits: Limits = DEFAULT_LIMITS,
) -> Result:
    """The input is a Phase 1 validated Market. Never infer a final liquidation."""
    if not market.bars:
        raise ValueError("empty market")
    if type(multiple) is not int or multiple not in (0, 1, 2):
        raise ValueError("invalid cost multiplier")
    if charges and (cfg.buy_fee or cfg.sell_fee):
        raise ValueError("cannot combine per-share and dated charges")
    cfg = replace(
        cfg,
        spread_bps=cfg.spread_bps * multiple,
        slippage_bps=cfg.slippage_bps * multiple,
        buy_fee=0 if charges else cfg.buy_fee * multiple,
        sell_fee=0 if charges else cfg.sell_fee * multiple,
    )
    engine = SessionEngine(strategy, cfg, CostBook(charges, multiple) if charges else None, limits)
    actions: dict[date, list[Action]] = defaultdict(list)
    seen: set[str] = set()
    for a in sorted(market.actions, key=lambda x: (x.ex_date, x.instrument_id, x.action_id)):
        if a.action_id in seen:
            raise ValueError("duplicate corporate action")
        actions[a.ex_date].append(a)
        seen.add(a.action_id)
    ordered = sorted(market.bars, key=lambda b: (b.session, b.instrument_id))
    if warmup:
        for bar in sorted(warmup.bars, key=lambda b: (b.session, b.instrument_id)):
            if bar.session >= ordered[0].session or bar.available_at >= ordered[0].available_at:
                raise ValueError("warm-up overlaps evaluation")
            engine.history[bar.instrument_id].append(bar)
        for action in warmup.actions:
            if action.ex_date >= ordered[0].session or action.known_at >= ordered[0].available_at:
                raise ValueError("action overlaps evaluation")
            engine.actions[action.instrument_id].append(action)
    for step, (session, group) in enumerate(groupby(ordered, key=lambda b: b.session)):
        engine.session_batch(step, list(group), actions.pop(session, []))
    if actions:
        raise ValueError("action without a market session")
    return result(engine, dataset, multiple)


def result(engine: SessionEngine, dataset: str = "", multiple: int = 1) -> Result:
    strategy = engine.strategy
    cfg = engine.cfg
    charges = engine.costs.rules if engine.costs else None
    parameters: dict[str, object] = (
        asdict(strategy) if is_dataclass(strategy) and not isinstance(strategy, type) else {}
    )
    return Result(
        cfg,
        type(strategy).__qualname__,
        parameters,
        dataset,
        tuple(engine.events),
        tuple(engine.curve),
        tuple(engine.orders.values()),
        tuple(engine.fills),
        tuple(engine.book.journal.entries),
        fee_model=charges.version if charges else "synthetic-per-share-v1",
        fee_digest=charges.digest if charges else "",
        cost_multiple=multiple,
        limits=engine.gateway.limits,
    )
