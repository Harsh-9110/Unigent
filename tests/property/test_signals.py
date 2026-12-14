from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from src.data.market import load
from src.data.signals import signal_history
from src.data.synthetic import generate


@settings(max_examples=15, deadline=None)
@given(st.integers(min_value=0, max_value=2**32 - 1))
def test_future_actions_and_prices_do_not_change_a_prefix(seed: int) -> None:
    files = generate(seed)
    assert files == generate(seed)
    market = load(files)
    at = market.bars[9].available_at
    key = market.bars[0].instrument_id
    prefix = signal_history(market, key, at)
    assert prefix
    # Perturb a later price for the same instrument. Deleting that price
    # alone would instead invalidate the required calendar grid.
    rows = files["bars.csv"].splitlines()
    cols = rows[-2].decode().split(",")
    higher = str(Decimal(cols[4]) + Decimal("0.01"))
    cols[4] = cols[6] = higher
    rows[-2] = ",".join(cols).encode()
    files["bars.csv"] = b"\n".join(rows) + b"\n"
    files["actions.csv"] = b"\n".join(files["actions.csv"].splitlines()[:-1]) + b"\n"
    changed = load(files)
    assert changed.bars[-2].close != market.bars[-2].close
    assert signal_history(changed, key, at) == prefix
