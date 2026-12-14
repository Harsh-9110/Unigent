"""Independent scanning model plus cross-language command-by-command comparison."""

import random
import subprocess
from pathlib import Path

import pytest

from src.lob.book import Book, Command, Reply, Row, Trade
from src.lob.protocol import parse, replay, wire

ROOT = Path(__file__).resolve().parents[2]


class Reference:
    """No price index. Pick each maker by scanning the whole arrival list."""

    def __init__(self) -> None:
        self.orders: list[Row] = []
        self.used: set[int] = set()

    def accept(self, c: Command) -> Reply:
        if c.id <= 0 or (c.op != "C" and min(c.qty, c.price) <= 0):
            return Reply("INVALID", [])
        if c.op == "A":
            if c.side not in ("B", "S"):
                return Reply("INVALID", [])
            if c.id in self.used:
                return Reply("DUPLICATE", [])
            self.used.add(c.id)
            side = c.side
        else:
            at = next((n for n, r in enumerate(self.orders) if r[2] == c.id), None)
            if at is None:
                return Reply("UNKNOWN", [])
            side, old, _, size = self.orders.pop(at)
            if c.op == "C":
                return Reply("OK", [])
            if old == c.price and size >= c.qty:
                self.orders.insert(at, (side, old, c.id, c.qty))
                return Reply("OK", [])
        fills = []
        left = c.qty
        while left:
            offers = [r for r in self.orders if r[0] != side]
            if not offers:
                break
            best = (min if side == "B" else max)(r[1] for r in offers)
            if (side == "B" and c.price < best) or (side == "S" and c.price > best):
                break
            maker = next(r for r in offers if r[1] == best)
            take = min(left, maker[3])
            fills.append(Trade(maker[2], c.id, best, take))
            left -= take
            idx = self.orders.index(maker)
            if take == maker[3]:
                self.orders.pop(idx)
            else:
                self.orders[idx] = (*maker[:3], maker[3] - take)
        if left:
            self.orders.append((side, c.price, c.id, left))
        return Reply("OK", fills)

    def sorted_rows(self) -> list[Row]:
        return sorted(self.orders, key=lambda r: (r[0], -r[1] if r[0] == "B" else r[1]))


def checked_stream(seed: int, n: int) -> list[Command]:
    rng = random.Random(seed)
    ref = Reference()
    actual = Book()
    commands = []
    for seq in range(1, n + 1):
        op = rng.choices(["A", "C", "M"], weights=[53, 19, 28])[0]
        price = rng.randint(97, 103)
        size = rng.randint(1, 20)
        row = rng.choice(ref.orders) if ref.orders and rng.randrange(6) else None
        id_ = row[2] if row else seq
        if op == "A":
            c = Command.add(id_ if rng.randrange(10) == 0 else seq, rng.choice("BS"), price, size)
        elif op == "C":
            c = Command.cancel(id_)
        else:
            c = Command.modify(id_, row[1] if row and rng.randrange(2) else price, size)
        if rng.randrange(32) == 0:
            c = c._replace(id=0)
        if op != "C" and rng.randrange(40) == 0:
            c = c._replace(qty=-1)
        commands.append(c)
        assert actual.apply(c) == ref.accept(c), (seed, seq, c)
        assert actual.snapshot() == ref.sorted_rows(), (seed, seq, c)
    return commands


@pytest.mark.parametrize("seed", range(32))
def test_reference(seed: int) -> None:
    checked_stream(seed, 400)


@pytest.fixture(scope="session")
def native() -> Path:
    subprocess.run(["make", "lob"], cwd=ROOT, check=True)
    return ROOT / "artifacts/bin/lob"


@pytest.mark.parametrize("seed", range(32))
def test_native(native: Path, seed: int) -> None:
    commands = checked_stream(seed, 400)
    data = wire(commands)
    assert [parse(s) for s in data.decode().splitlines()] == commands
    result = subprocess.run(
        [native, "--audit"], input=data, capture_output=True, check=True, timeout=10
    )
    assert result.stdout == replay(commands, audit=True)


def test_extremes_and_bad_input(native: Path) -> None:
    m = 2**63 - 1
    commands = [
        Command.add(m, "S", m, m),
        Command.add(1, "B", m, m - 1),
        Command.add(2, "Z", 1, 1),
        Command.modify(m, 1, 0),
        Command.cancel(1),
        Command.cancel(m),
        Command.add(m, "B", 1, 1),
        Command.modify(0, -1, 1),
    ]
    assert subprocess.check_output([native], input=wire(commands)) == replay(commands)
    for bad in [
        "A 1 B 20",
        "M 1 1 1 extra",
        "C +1",
        "A 1 B 3.0 4",
        "C 9223372036854775808",
        "D 0",
        "",
    ]:
        with pytest.raises(ValueError):
            parse(bad)
        result = subprocess.run(
            [native], input=f"A 1 B 20 1\n{bad}\n".encode(), capture_output=True
        )
        assert result.returncode == 2 and not result.stdout


def test_deep_sweep_across_fifty_levels(native: Path) -> None:
    commands = [Command.add(i, "B", 10000 + i % 50, 2) for i in range(1, 5001)]
    commands.extend(Command.cancel(i) for i in range(3, 5001, 3))
    commands.extend(Command.modify(i, 10070, 3) for i in range(1, 5001, 5))
    commands.append(Command.add(5001, "S", 10000, 20000))
    actual = subprocess.check_output([native], input=wire(commands), timeout=30)
    assert actual == replay(commands)
    trades = [row for row in actual.splitlines() if row.startswith(b"T ")]
    assert len(trades) == 3334
    assert trades[:2] == [b"T 7667 1 5001 10070 3", b"T 7667 11 5001 10070 3"]
    assert actual.endswith(b"S 7667 S 10000 5001 12665\n")


def test_published_trade_digest(native: Path) -> None:
    import json
    from hashlib import sha256

    from benchmarks.workload import generate

    record = json.loads((ROOT / "benchmarks/results.json").read_text())
    trial = record["trials"][0]
    cmds = generate(trial["seed"], record["count_per_seed"])
    data = wire(cmds)
    assert sha256(data).hexdigest() == trial["input_sha256"]
    output = subprocess.check_output([native], input=data, timeout=30)
    assert output == replay(cmds)
    assert sha256(output).hexdigest() == trial["transcript_sha256"]
    trades = b"".join(row for row in output.splitlines(True) if row.startswith(b"T "))
    assert sha256(trades).hexdigest() == trial["trades_sha256"]
