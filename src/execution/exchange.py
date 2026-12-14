"""One eligible close per order. No broker or intraday assumptions."""

from dataclasses import asdict, dataclass

from src.data.records import Bar

from .orders import Fill, Order, Side, State


@dataclass(frozen=True)
class Config:
    cash: int = 10_000_000
    spread_bps: int = 0
    slippage_bps: int = 0
    participation_bps: int = 10_000
    protection_bps: int = 1000
    delay: int = 0
    buy_fee: int = 0
    sell_fee: int = 0
    tick: int = 1

    def __post_init__(self) -> None:
        if any(type(v) is not int or v < 0 for v in asdict(self).values()):
            raise ValueError("nonnegative integer configuration required")
        if (
            not self.cash
            or not self.tick
            or self.protection_bps >= 10000
            or self.participation_bps > 10000
        ):
            raise ValueError("invalid capital, tick, protection or participation")
        if self.spread_bps + 2 * self.slippage_bps >= 20000:
            raise ValueError("invalid friction")

    def fee(self, side: Side) -> int:
        return self.buy_fee if side == "BUY" else self.sell_fee


def protection(price: int, side: Side, cfg: Config) -> int:
    # Round into the allowed interval, never enlarge the user's price protection.
    if side == "BUY":
        return price * (10000 + cfg.protection_bps) // (10000 * cfg.tick) * cfg.tick
    return -(-price * (10000 - cfg.protection_bps) // (10000 * cfg.tick)) * cfg.tick


def execution_price(close: int, side: Side, cfg: Config) -> int:
    cost = cfg.spread_bps + 2 * cfg.slippage_bps
    if side == "BUY":
        return -(-close * (20000 + cost) // (20000 * cfg.tick)) * cfg.tick
    return close * (20000 - cost) // (20000 * cfg.tick) * cfg.tick


def match(o: Order, bar: Bar, step: int, cfg: Config) -> Fill | str:
    if o.state != State.ACK or step != o.eligible or o.instrument_id != bar.instrument_id:
        raise ValueError("order not eligible for this bar")
    price = execution_price(bar.close, o.side, cfg)
    if price <= 0 or (price > o.limit if o.side == "BUY" else price < o.limit):
        return "PROTECTION"
    # The gateway permits at most one active order per instrument.
    qty = min(o.remaining, bar.volume * cfg.participation_bps // 10000)
    if not qty:
        return "NO_CAPACITY"
    return Fill(
        "F" + o.order_id,
        o.order_id,
        o.instrument_id,
        o.side,
        qty,
        price,
        qty * cfg.fee(o.side),
        step,
    )
