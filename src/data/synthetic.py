"""Small fictional market. Its sessions and rates have no real-world authority."""

from datetime import date, timedelta
from random import Random

from .records import HEADERS, Inputs


def money(paise: int) -> str:
    return f"{paise // 100}.{paise % 100:02}"


def generate(seed: int, days: int = 100) -> Inputs:
    if days < 100:
        raise ValueError("synthetic fixtures require at least 100 calendar days")
    rng = Random(seed)
    out = {name: [header] for name, header in HEADERS.items()}
    start = date(2025, 1, 1)
    dates = [start + timedelta(days=i) for i in range(days)]
    sessions = []
    for d in dates:
        opened = d.weekday() < 5 and d != date(2025, 2, 5)
        if opened:
            sessions.append(d)
        times = f"15:30,{d}T11:00:00Z" if opened else "CLOSED,"
        out["calendar.csv"].append(f"{d},{times}")
    rename = sessions[34]
    out["instruments.csv"] += [
        f"LAB1,ALPHA,EQ,{start},{rename - timedelta(days=1)}",
        f"LAB1,BETA,EQ,{rename},{dates[-1]}",
        f"LAB2,GAMMA,EQ,{start},{dates[-1]}",
    ]
    for idx, kind, terms in [
        (15, "SPLIT", "2,1,"),
        (32, "BONUS", "1,1,"),
        (50, "DIVIDEND", ",,1.00"),
    ]:
        out["actions.csv"].append(
            f"act{idx},LAB1,{kind},{sessions[idx]},{sessions[idx - 2]}T11:30:00Z,{terms}"
        )
    levels = [40000, 20000]
    for idx, d in enumerate(sessions):
        for j, symbol in enumerate(("ALPHA" if d < rename else "BETA", "GAMMA")):
            o = levels[j]
            if j == 0:
                if idx in (15, 32):
                    o //= 2
                elif idx == 50:
                    o -= 100
            c = o + rng.randint(-60, 60)
            h = max(o, c) + rng.randint(0, 30)
            low = min(o, c) - rng.randint(0, 30)
            volume = rng.randint(1, 20000) if idx != 40 else 0
            prices = ",".join(map(money, (o, h, low, c)))
            out["bars.csv"].append(f"{d},{symbol},EQ,{prices},{volume}")
            levels[j] = c
    return {name: ("\n".join(lines) + "\n").encode() for name, lines in out.items()}


def basket_market(seed: int, days: int) -> Inputs:
    """Five fictional paths with a common shock, independent noise and rotating drift."""
    calendar = generate(seed, days)["calendar.csv"]
    rng = Random(seed)
    names = ("ASH", "BIRCH", "CEDAR", "ELM", "OAK")
    out = {name: [header] for name, header in HEADERS.items()}
    levels = [10000, 20000, 35000, 45000, 60000]
    last = date(2025, 1, 1) + timedelta(days=days - 1)
    for name in names:
        out["instruments.csv"].append(f"LAB{name},{name},EQ,2025-01-01,{last}")
    for idx, line in enumerate(calendar.decode().splitlines()[1:]):
        out["calendar.csv"].append(line)
        if "CLOSED" in line:
            continue
        common = rng.randint(-100, 100)
        for j, name in enumerate(names):
            o = levels[j]
            move = common + rng.randint(-200, 200) + ((idx // 55 + j) % 5 - 2) * 9
            c = levels[j] = o + o * move // 10_000
            prices = ",".join(map(money, (o, max(o, c) + 20, min(o, c) - 20, c)))
            out["bars.csv"].append(f"{line[:10]},{name},EQ,{prices},{rng.randint(12000, 80000)}")
    return {k: ("\n".join(v) + "\n").encode() for k, v in out.items()}
