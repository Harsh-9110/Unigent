"""Illustrative NSE delivery charges, using only integers and explicit dated rules."""

import tomllib
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from itertools import pairwise
from pathlib import Path

from .orders import Side

DEFAULT = Path(__file__).resolve().parents[2] / "configs/india.toml"
CRORE = 1_000_000_000


def rounded(n: int, d: int) -> int:
    return (2 * n + d) // (2 * d)


@dataclass(frozen=True)
class Period:
    start: date
    end: date
    exchange: int
    ipft: int
    source: str


@dataclass(frozen=True)
class Schedule:
    version: str
    digest: str
    periods: tuple[Period, ...]
    brokerage: int
    stt: int
    sebi: int
    stamp_buy: int
    gst_percent: int
    dp_sell_paise: int

    @classmethod
    def read(cls, path: Path = DEFAULT) -> "Schedule":
        raw = path.read_bytes()
        cfg = tomllib.loads(raw.decode())
        try:
            periods = tuple(Period(**r) for r in cfg.pop("periods"))
            sources = cfg.pop("sources")
            reviewed = cfg.pop("reviewed")
            rates = [v for k, v in cfg.items() if k != "version"] + [
                n for p in periods for n in (p.exchange, p.ipft)
            ]
            if (
                not periods
                or not cfg["version"]
                or any(type(v) is not int or v < 0 for v in rates)
                or any(
                    type(p.start) is not date
                    or type(p.end) is not date
                    or p.start > p.end
                    or p.end > reviewed
                    for p in periods
                )
                or any((b.start - a.end).days != 1 for a, b in pairwise(periods))
                or set(sources) != {"levies", "brokerage_gst", "stt", "dp", "historical_dp"}
                or any(
                    not isinstance(s, str) or not s.startswith("https://")
                    for s in [*sources.values(), *(p.source for p in periods)]
                )
            ):
                raise ValueError("invalid charge coverage, rate or source")
            return cls(digest=sha256(raw).hexdigest(), periods=periods, **cfg)
        except (KeyError, TypeError) as exc:
            raise ValueError("incomplete charge schedule") from exc

    def period(self, day: date) -> Period:
        for period in self.periods:
            if period.start <= day <= period.end:
                return period
        raise ValueError(f"missing delivery charge coverage on {day}")


class CostBook:
    """One account per run. Difference cumulative amounts to avoid per-fill rounding."""

    def __init__(self, rules: Schedule, multiple: int) -> None:
        if type(multiple) is not int or multiple not in (0, 1, 2):
            raise ValueError("expected 0x, 1x or 2x")
        self.rules = rules
        self.multiple = multiple
        self._gross: dict[tuple[date, str, Side], int] = {}

    def _amounts(self, p: Period, side: Side, gross: int) -> dict[str, int]:
        r = self.rules
        scaled = gross * self.multiple
        charges = {
            k: rounded(scaled * rate, CRORE)
            for k, rate in {
                "brokerage": r.brokerage,
                "exchange": p.exchange,
                "ipft": p.ipft,
                "sebi": r.sebi,
                "stamp": r.stamp_buy if side == "BUY" else 0,
            }.items()
        }
        charges["stt"] = 100 * rounded(scaled * r.stt, 100 * CRORE)
        charges["dp"] = r.dp_sell_paise * self.multiple if side == "SELL" and gross else 0
        services = sum(charges[k] for k in ("brokerage", "exchange", "ipft", "sebi", "dp"))
        charges["gst"] = rounded(services * r.gst_percent, 100)
        return charges

    def budget(self, side: Side, gross: int) -> int:
        return max(sum(self._amounts(p, side, gross).values()) for p in self.rules.periods)

    def charge(self, day: date, instrument: str, side: Side, gross: int) -> dict[str, int]:
        if type(gross) is not int or gross <= 0 or side not in ("BUY", "SELL") or not instrument:
            raise ValueError("invalid delivery fill")
        p = self.rules.period(day)
        key = day, instrument, side
        old = self._gross.get(key, 0)
        before = self._amounts(p, side, old)
        after = self._amounts(p, side, old + gross)
        self._gross[key] = old + gross
        return {k: v - before[k] for k, v in after.items()}
