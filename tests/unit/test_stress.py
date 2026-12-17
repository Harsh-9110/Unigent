from src.backtest.stress import SEEDS, aggregate, capacity
from src.strategy.active import RULES


def test_limits_and_fixed_replicates() -> None:
    assert capacity(32, 4 * 1024**3) == 6
    assert capacity(8, 16 * 1024**3) == 8
    assert capacity(48, 128 * 1024**3) == len(SEEDS)
    assert capacity(1, 128 * 1024**2) == 1


def test_loss_can_beat_benchmark_without_passing() -> None:
    def sample(n: int) -> dict[str, int]:
        return dict(net_paise=n, halts=0, rejections=0, partial_orders=0, fills=10)

    def fake(net: int) -> dict[str, dict[str, dict[str, int]]]:
        return {
            k: {s: sample(-500 if k == "hold" else net) for s in ("0x", "1x", "2x", "late")}
            for k in ("hold", *RULES)
        }

    a, b, c, d = fake(-200), fake(300), fake(700), fake(400)
    b["ridge"]["2x"]["rejections"] = 1
    c["ridge"]["late"]["net_paise"] = -100
    row = aggregate([a, b, c, d])["ridge"]
    assert row["beats_hold"] == 4 and row["profitable"] == 3
    assert row["clean_stress"] == 1 and row["worst_paise"] == -200
    assert row["median_paise"] == 350
