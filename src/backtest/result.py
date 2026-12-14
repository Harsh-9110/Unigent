"""Canonical JSON trace. No host paths, elapsed time or wall clock."""

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime
from hashlib import sha256

from src.events.queue import Event
from src.execution.exchange import Config
from src.execution.orders import Fill, Order
from src.portfolio.journal import Entry
from src.portfolio.ledger import Balance
from src.risk.gateway import Limits


def serialize(value: object) -> str:
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"unsupported trace value {type(value)}")


def encode(value: object) -> bytes:
    return (
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=serialize, allow_nan=False)
        + "\n"
    ).encode()


@dataclass(frozen=True)
class Result:
    config: Config
    strategy: str
    parameters: dict[str, object]
    dataset: str
    events: tuple[Event, ...]
    curve: tuple[Balance, ...]
    orders: tuple[Order, ...]
    fills: tuple[Fill, ...]
    journal: tuple[Entry, ...]
    seed: int | None = None
    source: str = "memory"
    fee_model: str = "synthetic-per-share-v1"
    fee_digest: str = ""
    cost_multiple: int = 1
    limits: Limits = Limits()
    metrics: dict[str, object] = field(default_factory=dict)

    def encode(self) -> bytes:
        return encode(
            {
                "schema": 1,
                "settlement": "next-observed-session",
                "execution": "protected-close-v1",
                **asdict(self),
            }
        )

    @property
    def digest(self) -> str:
        return sha256(self.encode()).hexdigest()
