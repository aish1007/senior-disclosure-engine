import sqlite3
from contextlib import closing

from flask import current_app


def connect() -> sqlite3.Connection:
  # DATABASE_URL looks like sqlite:///./acme.db; the part after "sqlite:///" is the file path.
  path = current_app.config["DATABASE_URL"].removeprefix("sqlite:///")
  conn = sqlite3.connect(database=path)
  conn.row_factory = sqlite3.Row
  conn.execute("PRAGMA foreign_keys = ON")
  return conn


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
