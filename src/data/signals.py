from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction

from .market import factor
from .records import DataError, Market


def signal_history(market: Market, instrument_id: str, as_of: datetime) -> dict[date, Decimal]:
    """Adjusted closes in paise, rebased to the last published session at the cutoff."""
    if as_of.tzinfo is None:
        raise DataError("timezone offset required for as_of")
    actions = {
        a.ex_date: a
        for a in market.actions
        if a.instrument_id == instrument_id and a.known_at <= as_of
    }
    history: dict[date, Decimal] = {}
    multiplier = Fraction(1)
    with localcontext() as ctx:
        ctx.prec = 38
        ctx.rounding = ROUND_HALF_EVEN
        for bar in reversed(market.bars):
            if bar.instrument_id != instrument_id or bar.available_at > as_of:
                continue
            value = bar.close * multiplier
            history[bar.session] = Decimal(value.numerator) / Decimal(value.denominator)
            if bar.session in actions:
                multiplier *= factor(actions[bar.session])
    return dict(reversed(history.items()))
