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
    alternate = generate(seed + 1)
    rows = files["bars.csv"].splitlines()
    rows[-1] = alternate["bars.csv"].splitlines()[-1]
    # Change future volume only and remove a future dividend.
    rows[-1] = (
        files["bars.csv"].splitlines()[-1].rsplit(b",", 1)[0] + b"," + rows[-1].rsplit(b",", 1)[1]
    )
    files["bars.csv"] = b"\n".join(rows) + b"\n"
    files["actions.csv"] = b"\n".join(files["actions.csv"].splitlines()[:-1]) + b"\n"
    assert signal_history(load(files), key, at) == prefix
