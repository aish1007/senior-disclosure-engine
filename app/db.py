import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from flask import current_app, g

# The DDL in the design doc is the DDL that runs, so the two can't drift apart.
SCHEMA_PATH = Path(__file__).resolve().parent.parent / "docs" / "schema.sql"


def connect() -> sqlite3.Connection:
    # DATABASE_URL looks like sqlite:///./acme.db; the part after "sqlite:///" is the file path.
    path = current_app.config["DATABASE_URL"].removeprefix("sqlite:///")
    # isolation_level=None: no hidden transactions. Writes that belong together use transaction().
    conn = sqlite3.connect(database=path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db() -> sqlite3.Connection:
    """One connection per request, closed by close_db."""
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(_error=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def transaction(conn: sqlite3.Connection):
    """All or nothing. BEGIN IMMEDIATE takes the write lock up front, so nothing can change between our reads and writes."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def init_db() -> None:
    """Create the schema on first start. Safe to call on every start."""
    with closing(connect()) as conn:
        conn.execute("PRAGMA journal_mode = WAL")  # readers don't wait for the writer
        if conn.execute("SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'template_versions'").fetchone() is None:
            conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))


def list_tables() -> list[str]:
    """Return the user-defined tables in the configured SQLite database."""
    with closing(connect()) as conn:
        rows = conn.execute(
            """
            SELECT name
            FROM sqlite_schema
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

    return [row["name"] for row in rows]
