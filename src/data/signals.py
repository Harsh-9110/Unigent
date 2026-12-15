from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Context, Decimal
from fractions import Fraction

from .market import factor
from .records import DataError, Market


def exact_history(market: Market, instrument_id: str, as_of: datetime) -> dict[date, Fraction]:
    """Adjusted closes in paise, rebased to the last published session at the cutoff."""
    if as_of.tzinfo is None:
        raise DataError("timezone offset required for as_of")
    actions = {
        a.ex_date: a
        for a in market.actions
        if a.instrument_id == instrument_id and a.known_at <= as_of
    }
    history: dict[date, Fraction] = {}
    multiplier = Fraction(1)
    for bar in reversed(market.bars):
        if bar.instrument_id != instrument_id or bar.available_at > as_of:
            continue
        history[bar.session] = bar.close * multiplier
        if bar.session in actions:
            multiplier *= factor(actions[bar.session])
    return dict(reversed(history.items()))


def decimal_price(value: Fraction) -> Decimal:
    return Context(prec=38, rounding=ROUND_HALF_EVEN).divide(
        Decimal(value.numerator), Decimal(value.denominator)
    )


def signal_history(market: Market, instrument_id: str, as_of: datetime) -> dict[date, Decimal]:
    return {day: decimal_price(x) for day, x in exact_history(market, instrument_id, as_of).items()}
