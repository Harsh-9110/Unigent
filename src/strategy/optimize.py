"""Greedy mean-variance approximation, fixed risk aversion and 1% budget steps."""

from itertools import pairwise


def allocate(forecasts: dict[str, int], histories: dict[str, tuple[int, ...]]) -> dict[str, int]:
    weights = dict.fromkeys(histories, 0)
    names = sorted(i for i, h in histories.items() if len(h) >= 21 and forecasts[i] > 0)
    # Center 20 daily bps returns without rounding the mean. Shrink 50% toward diagonal.
    centered = {}
    for i in names:
        r = [(b - a) * 10_000 // a for a, b in pairwise(histories[i][-21:])]
        total = sum(r)
        centered[i] = [20 * x - total for x in r]
    cov = {
        (i, j): sum(x * y for x, y in zip(centered[i], centered[j], strict=True))
        // (400 * 19 * (1 if i == j else 2))
        for i in names
        for j in names
    }

    # Maximize daily expected return minus 10/2 times daily variance.
    # Forecast in 5-day bps, weights in percentage points, covariance in bps squared.
    def gain(i: str) -> int:
        risk = cov[i, i] + 2 * sum(weights[j] * cov[i, j] for j in names)
        return 2 * 100 * 10_000 * forecasts[i] - 5 * 10 * risk

    for _ in range(85):
        eligible = [i for i in names if weights[i] < 30]
        if not eligible:
            break
        best = max(eligible, key=gain)
        if gain(best) <= 0:
            break
        weights[best] += 1
    return weights
