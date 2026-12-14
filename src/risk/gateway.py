"""Pre-trade checks for this phase's single-writer, fully funded simulation."""

from src.execution.exchange import Config
from src.execution.orders import Order
from src.portfolio.ledger import Ledger


def review(order: Order, book: Ledger, cfg: Config, budget: int | None = None) -> str | None:
    try:
        book.reserve(order, cfg.fee(order.side), budget=budget)
    except ValueError as exc:
        if str(exc) in {"CASH", "SHARES", "DUPLICATE_ID"}:
            return str(exc)
        raise
    return None
