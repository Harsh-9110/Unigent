"""One SQL transaction per session or control. The head fences concurrent writers."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path

from sqlalchemy import (
    URL,
    Column,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    insert,
    make_url,
    select,
    update,
)
from sqlalchemy.engine import Connection

from src.backtest.result import encode
from src.execution.orders import Fill
from src.portfolio.journal import Entry


class IntegrityError(ValueError):
    """A run cannot be reconciled. Refuse to trade."""


class StaleWriter(RuntimeError):
    """A different writer committed first. Discard in-memory state."""


def canonical(value: object) -> str:
    return encode(value).decode()


def digest(data: str) -> str:
    return sha256(data.encode()).hexdigest()


meta = MetaData()


def run_key() -> Column[str]:
    return Column("run_id", String(128), primary_key=True)


runs = Table(
    "paper_runs",
    meta,
    run_key(),
    Column("manifest", Text, nullable=False),
    Column("revision", Integer, nullable=False),
    Column("tip", String(64), nullable=False),
    Column("projection", Text, nullable=False),
)
batches = Table(
    "paper_batches",
    meta,
    run_key(),
    Column("revision", Integer, primary_key=True),
    Column("payload", Text, nullable=False),
    Column("digest", String(64), nullable=False),
)


def detail(name: str) -> Table:
    return Table(
        name,
        meta,
        run_key(),
        Column("item_id", Text, primary_key=True),
        Column("payload", Text, nullable=False),
    )


fills = detail("paper_fills")
postings = detail("paper_postings")


@dataclass(frozen=True)
class Head:
    revision: int
    tip: str
    projection: str


@dataclass(frozen=True)
class History:
    head: Head
    payloads: list[str]
    trades: dict[str, str]
    journal: dict[str, str]


def trade_rows(items: list[Fill]) -> dict[str, str]:
    return {f.fill_id: canonical(asdict(f)) for f in items}


def entries(items: list[Entry]) -> dict[str, str]:
    return {e.entry_id: canonical(asdict(e)) for e in items}


class Store:
    def __init__(self, path: Path | str, run_id: str, manifest: str) -> None:
        if not run_id.strip() or len(run_id) > 128:
            raise ValueError("invalid run ID")
        self.run_id, self.manifest = run_id, manifest
        if isinstance(path, Path):
            path.parent.mkdir(parents=True, exist_ok=True)
            url = URL.create("sqlite", database=str(path.resolve()))
        else:
            url = make_url(path)
            if (
                url.drivername != "postgresql+psycopg"
                or url.host not in {"127.0.0.1", "::1"}
                or url.query
            ):
                raise ValueError("use a local PostgreSQL URL without parameters")
        self.engine = create_engine(url, hide_parameters=True)
        meta.create_all(self.engine)
        self._locked: Connection | None = None

    @contextmanager
    def _connection(self) -> Iterator[Connection]:
        if self._locked is not None:
            yield self._locked
            return
        with self.engine.begin() as c:
            if c.dialect.name == "sqlite":
                # sqlite3 legacy transactions otherwise begin only at first DML.
                c.exec_driver_sql("BEGIN IMMEDIATE")
            yield c

    @contextmanager
    def exclusive(self) -> Iterator[Connection]:
        if self._locked is not None:
            yield self._locked
            return
        # read() takes the PostgreSQL head row FOR UPDATE. Keep that lock
        # through the subsequent control commit on this same connection.
        with self._connection() as c:
            self._locked = c
            try:
                yield c
            finally:
                self._locked = None

    def _write(self, c: Connection, table: Table, rows: dict[str, str]) -> None:
        if rows:
            c.execute(
                insert(table),
                [dict(run_id=self.run_id, item_id=k, payload=v) for k, v in rows.items()],
            )

    def _read(self, c: Connection, table: Table) -> dict[str, str]:
        stmt = select(table.c.item_id, table.c.payload).where(table.c.run_id == self.run_id)
        return {k: v for k, v in c.execute(stmt)}

    def read(self, initial: str, opening: list[Entry], create: bool) -> History:
        with self._connection() as c:
            stmt = select(runs).where(runs.c.run_id == self.run_id).with_for_update()
            row = c.execute(stmt).mappings().one_or_none()
            tip = digest(self.manifest)
            if row is None:
                if not create:
                    raise IntegrityError("unknown paper run")
                if any(
                    c.scalar(select(t.c.run_id).where(t.c.run_id == self.run_id).limit(1))
                    for t in (batches, fills, postings)
                ):
                    raise IntegrityError("orphan records")
                head = Head(0, tip, initial)
                c.execute(
                    insert(runs).values(run_id=self.run_id, manifest=self.manifest, **asdict(head))
                )
                self._write(c, postings, entries(opening))
            else:
                if row["manifest"] != self.manifest:
                    raise IntegrityError("pinned run inputs changed")
                head = Head(row["revision"], row["tip"], row["projection"])
            payloads: list[str] = []
            query = (
                select(batches).where(batches.c.run_id == self.run_id).order_by(batches.c.revision)
            )
            for item in c.execute(query).mappings():
                payloads.append(item["payload"])
                tip = digest(tip + payloads[-1])
                if item["revision"] != len(payloads) or item["digest"] != tip:
                    raise IntegrityError("broken event chain")
            if head.tip != tip or head.revision != len(payloads):
                raise IntegrityError("incomplete event history")
            return History(head, payloads, self._read(c, fills), self._read(c, postings))

    def append(
        self, old: Head, payload: str, projection: str, trades: list[Fill], journal: list[Entry]
    ) -> Head:
        new = Head(old.revision + 1, digest(old.tip + payload), projection)
        with self._connection() as c:
            stmt = update(runs).where(
                runs.c.run_id == self.run_id,
                runs.c.manifest == self.manifest,
                runs.c.revision == old.revision,
                runs.c.tip == old.tip,
                runs.c.projection == old.projection,
            )
            if c.execute(stmt.values(**asdict(new))).rowcount != 1:
                raise StaleWriter("paper head changed, reopen and reconcile")
            c.execute(
                insert(batches).values(
                    run_id=self.run_id, revision=new.revision, payload=payload, digest=new.tip
                )
            )
            self._write(c, fills, trade_rows(trades))
            self._write(c, postings, entries(journal))
        return new
