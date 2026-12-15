from datetime import UTC, datetime, timedelta

import pytest

from src.execution.exchange import Config
from src.execution.orders import Order
from src.portfolio.ledger import Ledger
from src.risk.gateway import Gateway, Limits

T = datetime(2025, 1, 2, 11, tzinfo=UTC)


def test_unknown_state_limits_duplicates_and_exact_rate_window() -> None:
    cfg = Config()
    b = Ledger(5000)
    g = Gateway(Limits(max_order_paise=1000, max_shares=5, orders_per_second=2))

    def ask(key: str, q: int, price: int, now: datetime = T) -> str | None:
        return g.review(Order(key, key, "BUY", q, price, 0, 1), b, cfg, now, None)

    assert ask("unknown", 1, 100) == "STALE"
    g.observe(T, T, T)
    assert ask("1", 5, 201) == "MAX_ORDER"
    assert ask("1", 5, 201) == "DUPLICATE_ID"
    assert ask("2", 6, 100) == "MAX_POSITION"
    assert ask("3", 1, 100) == "RATE"
    assert ask("4", 1, 100, T + timedelta(milliseconds=999)) == "RATE"
    assert ask("5", 1, 100, T + timedelta(seconds=1)) is None
    assert b.available == 4900


def test_daily_loss_equal_limit_and_invalid_policy() -> None:
    g = Gateway(Limits(daily_loss_paise=50))
    assert not g.mark(1000, 951)
    assert g.mark(1000, 950)
    assert g.halt == "DAILY_LOSS"
    with pytest.raises(ValueError):
        Limits(max_shares=0)


def test_pending_buys_consume_position_capacity() -> None:
    g = Gateway(Limits(max_shares=5))
    g.observe(T, T, T)
    b = Ledger(5000)
    assert g.review(Order("1", "A", "BUY", 4, 100, 0, 1), b, Config(), T, None) is None
    assert g.review(Order("2", "A", "BUY", 2, 100, 0, 1), b, Config(), T, None) == "MAX_POSITION"
    assert b.available == 4600


def test_order_deadline_is_measured_from_publication() -> None:
    g = Gateway(Limits(max_lag_seconds=5))
    book = Ledger(1000)
    g.observe(T, T, T + timedelta(seconds=4))
    first = Order("1", "A", "BUY", 1, 100, 0, 1)
    late = Order("2", "A", "BUY", 1, 100, 0, 1)
    deadline = T + timedelta(seconds=5)
    assert g.review(first, book, Config(), deadline, None) is None
    assert g.review(late, book, Config(), deadline + timedelta(microseconds=1), None) == "STALE"
    assert book.available == 900
    assert not g.fresh and g.halt == "STALE"
