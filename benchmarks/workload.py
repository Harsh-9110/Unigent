"""Choose live IDs offline, then freeze the same tape for both implementations."""

from random import Random

from src.lob.book import Book, Command


def generate(seed: int, count: int) -> list[Command]:
    rng = Random(seed)
    book = Book()
    ids: list[int] = []
    index: dict[int, int] = {}
    leaves: dict[int, int] = {}
    prices: dict[int, int] = {}
    commands = []

    def drop(i: int) -> None:
        last = ids[-1]
        ids[index[i]] = last
        index[last] = index[i]
        ids.pop()
        del index[i], leaves[i], prices[i]

    for seq in range(1, count + 1):
        p = rng.randint(9975, 10025)
        qty = rng.randint(1, 100)
        choice = rng.randrange(100)
        if choice < 55 or not ids:
            c = Command.add(seq, rng.choice("BS"), p, qty)
            index[seq] = len(ids)
            ids.append(seq)
        elif choice < 80:
            c = Command.cancel(rng.choice(ids))
        else:
            i = rng.choice(ids)
            c = Command.modify(i, prices[i] if rng.randrange(2) else p, qty)
        commands.append(c)
        reply = book.apply(c)
        if reply.status != "OK":
            raise ValueError(f"workload generator failed at {seq}")
        if c.op == "C":
            drop(c.id)
            continue
        leaves[c.id], prices[c.id] = qty, c.price
        for trade in reply.trades:
            leaves[trade.maker] -= trade.qty
            leaves[c.id] -= trade.qty
            if not leaves[trade.maker]:
                drop(trade.maker)
        if not leaves[c.id]:
            drop(c.id)
    return commands
