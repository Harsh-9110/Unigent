"""Positive amounts are debits and negative amounts are credits, in paise."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    entry_id: str
    lines: tuple[tuple[str, int], ...]


class Journal:
    def __init__(self) -> None:
        self.entries: list[Entry] = []
        self.accounts: dict[str, int] = {}
        self._ids: set[str] = set()

    def append(self, entry: Entry) -> None:
        if entry.entry_id in self._ids or not entry.entry_id:
            raise ArithmeticError("duplicate or empty entry ID")
        if (
            len(entry.lines) < 2
            or any(type(v) is not int for _, v in entry.lines)
            or sum(v for _, v in entry.lines) != 0
        ):
            raise ArithmeticError("unbalanced entry")
        self._ids.add(entry.entry_id)
        self.entries.append(entry)
        for name, value in entry.lines:
            self.accounts[name] = self.accounts.get(name, 0) + value

    def post(self, entry_id: str, **amounts: int) -> None:
        self.append(Entry(entry_id, tuple(amounts.items())))


def totals(entries: Iterable[Entry]) -> dict[str, int]:
    """Reconstruct financial balances without strategies, matching or marks."""
    journal = Journal()
    for entry in entries:
        journal.append(entry)
    return journal.accounts
