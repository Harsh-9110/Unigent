"""Rolling pooled ridge regression with bounded features and exact normal equations."""

from collections.abc import Iterator
from fractions import Fraction


def change(p: int, q: int) -> int:
    return max(-2000, min(2000, (p - q) * 10_000 // q))


def features(h: tuple[int, ...], t: int) -> tuple[int, ...]:
    return (
        100,
        change(h[t], h[t - 1]),
        change(h[t], h[t - 5]),
        change(h[t], h[t - 15]),
        sum(abs(change(h[s], h[s - 1])) for s in range(t - 4, t + 1)) // 5,
    )


def examples(h: tuple[int, ...]) -> Iterator[tuple[tuple[int, ...], int]]:
    for t in range(15, len(h) - 6):
        yield features(h, t), change(h[t + 6], h[t + 1])


def predict(histories: dict[str, tuple[int, ...]]) -> dict[str, int]:
    # Fixed L2 penalty on all five coefficients, including scaled intercept.
    n = 5
    gram = [[250_000 * int(i == j) for j in range(n)] + [0] for i in range(n)]
    count = 0
    for h in histories.values():
        for x, y in examples(h):
            count += 1
            for row, xi in zip(gram, x, strict=True):
                for j, v in enumerate((*x, y)):
                    row[j] += xi * v
    if count < 60:
        return dict.fromkeys(histories, 0)
    # Positive definite even for perfectly correlated columns.
    a = [list(map(Fraction, row)) for row in gram]
    for i in range(n):
        a[i] = [v / a[i][i] for v in a[i]]
        for j in range(n):
            if i != j:
                a[j] = [v - a[j][i] * u for v, u in zip(a[j], a[i], strict=True)]
    return {
        k: round(sum(row[-1] * v for row, v in zip(a, features(h, len(h) - 1), strict=True)))
        if len(h) >= 22
        else 0
        for k, h in histories.items()
    }
