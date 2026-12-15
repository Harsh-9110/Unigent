"""Offline conversion and validation-first research on five user-selected EQ names."""

import argparse
import csv
import io
import re
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from src.backtest.study import rupees, study

from .bundle import ingest
from .market import sessions, universe
from .records import HEADERS, UDIFF, DataError, Inputs, day

ROOT = Path(__file__).resolve().parents[2]
BARS = HEADERS["bars.csv"].split(",")
HISTORY = "date,symbol,series,open,high,low,close,volume".split(",")
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
MAX_BYTES = 64 * 1024 * 1024


def initialize(source: Path, start: date | None = None, end: date | None = None) -> None:
    if (start is None) != (end is None) or (start and end and start > end):
        raise DataError("provide both --start and --end in chronological order")
    (source / "prices").mkdir(parents=True, exist_ok=True)
    for name, header in HEADERS.items():
        if name != "bars.csv" and not (source / name).exists():
            with (source / name).open("x", encoding="utf-8", newline="") as f:
                f.write(header + "\n")
                if name == "calendar.csv" and start and end:
                    for n in range((end - start).days + 1):
                        f.write(f"{start + timedelta(days=n)},,\n")


def price_files(directory: Path) -> Iterator[tuple[str, bytes]]:
    """Read CSV members in place. Never extract user archive paths."""
    for path in sorted(directory.iterdir()):
        if path.suffix.lower() == ".csv":
            if path.stat().st_size > MAX_BYTES:
                raise DataError(f"{path.name} exceeds 64 MiB")
            yield path.name, path.read_bytes()
        elif path.suffix.lower() == ".zip":
            try:
                with ZipFile(path) as archive:
                    files = [m for m in archive.infolist() if m.filename.lower().endswith(".csv")]
                    if not files or sum(m.file_size for m in files) > MAX_BYTES:
                        raise DataError(f"{path.name} needs CSV members totalling at most 64 MiB")
                    for member in files:
                        yield f"{path.name}/{member.filename}", archive.read(member)
            except (BadZipFile, RuntimeError, NotImplementedError) as exc:
                raise DataError(f"{path.name} is not a supported ZIP") from exc
        else:
            raise DataError(f"unexpected file in prices directory {path.name}")


def date_text(value: str) -> str:
    match = re.fullmatch(r"(\d{1,2})-([a-z]{3})-(\d{4})", value.lower())
    if match and match[2] in MONTHS:
        return f"{match[3]}-{MONTHS.index(match[2]) + 1:02}-{int(match[1]):02}"
    return value


def ungroup(value: str) -> str:
    if "," in value:
        if not re.fullmatch(
            r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]+)?", value
        ):
            raise DataError("invalid thousands grouping")
        return value.replace(",", "")
    return value


def parse_prices(name: str, raw: bytes) -> Iterator[list[str]]:
    try:
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        header = [s.strip().lower() for s in next(reader, [])]
        if "" in header or len(header) != len(set(header)):
            raise DataError(f"{name} has empty or duplicate columns")
        layouts = [
            cols for cols in ([c.lower() for c in UDIFF], BARS, HISTORY) if set(cols) <= set(header)
        ]
        if len(layouts) != 1:
            raise DataError(f"{name} needs one supported price header. See docs/nse_windows.md")
        indices = [header.index(col) for col in layouts[0]]
        for row in reader:
            if len(row) != len(header):
                raise DataError(f"{name} line {reader.line_num} has the wrong column count")
            yield [row[i].strip() for i in indices]
    except (UnicodeError, csv.Error) as exc:
        raise DataError(f"{name} is not valid UTF-8 CSV") from exc


def convert(source: Path) -> Inputs:
    files = {name: (source / name).read_bytes() for name in HEADERS if name != "bars.csv"}
    calendar = sessions(files)
    mapping = universe(files, calendar)
    if len(set(mapping.values())) != 5 or len(mapping) != 5 * len(calendar):
        raise DataError("require exactly five stable EQ instruments on every open session")
    symbols = {symbol for _, symbol in mapping}
    chosen = []
    for name, raw in price_files(source / "prices"):
        for date_value, symbol, series, *values in parse_prices(name, raw):
            if series != "EQ" or symbol not in symbols:
                continue
            d = day(date_text(date_value))
            if d not in calendar:
                raise DataError(f"{name} contains a closed or out-of-range session {d}")
            if (d, symbol) not in mapping:
                raise DataError(f"{name} contains an inactive symbol on {d}")
            chosen.append([d.isoformat(), symbol, series, *map(ungroup, values)])
    if not chosen:
        raise DataError("no matching EQ prices in prices directory")
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(BARS)
    writer.writerows(sorted(chosen))
    files["bars.csv"] = output.getvalue().encode()
    return files


def research(source: Path, store: Path) -> None:
    print("SIMULATED | five-stock walk-forward validation")
    files = convert(source)
    with TemporaryDirectory() as tmp:
        for name, content in files.items():
            (Path(tmp) / name).write_bytes(content)
        folder = ingest(store, source=Path(tmp))
    report = study(folder, store)
    row = report["comparison"]["1"]
    strategy, benchmark = row["strategy"], row["benchmark"]
    edge = row["excess_paise"]
    if (
        benchmark["trades"] < 5 * len(report["folds"])
        or not strategy["fills"]
        or any(
            arm["halts"] or arm["rejections"] or arm["partial_orders"]
            for arm in (strategy, benchmark)
        )
    ):
        print(
            "Inconclusive comparison with buy-and-hold. Review fills, halts and rejected or partial orders."
        )
    else:
        relation = "beat" if edge > 0 else "trailed" if edge < 0 else "tied"
        print(
            f"After 1x modeled costs the strategy {relation} buy-and-hold by INR {rupees(abs(edge))}."
        )
    if report["timing_sensitive"]:
        print("One extra session of delay reversed the comparison.")
    print("Validation only. Final test remains locked. No orders sent.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "run"))
    parser.add_argument(
        "--actions-checked",
        action="store_true",
        help="Confirm full corporate action history was checked",
    )
    parser.add_argument("--start", type=day, help="First date for a new blank calendar")
    parser.add_argument("--end", type=day, help="Last date for a new blank calendar")
    args = parser.parse_args()
    source = ROOT / "private/nse-five"
    try:
        if args.action == "init":
            initialize(source, args.start, args.end)
            print(f"Fill in {source} following docs/nse_windows.md. Existing files preserved.")
        elif args.start or args.end:
            parser.error("date arguments only create a blank calendar during init")
        elif not args.actions_checked:
            parser.error("verify actions.csv against your source, then specify --actions-checked")
        else:
            research(source, ROOT / "artifacts/datasets")
    except (ValueError, OSError, ArithmeticError) as exc:
        parser.exit(1, f"Stopped. {exc}\n")


if __name__ == "__main__":
    main()
