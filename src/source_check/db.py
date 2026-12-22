"""Local Postgres for the demo: start it, reset it, query it, print results."""

from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row
from testcontainers.community.postgres import PostgresContainer

SQL_DIR = Path(__file__).resolve().parents[2] / "assets" / "sql"
APPROACHES = ("trust", "ignore", "verify")


def start_postgres(image: str = "postgres:17") -> tuple[PostgresContainer, str]:
    """Start Postgres in Docker. Returns the container (stop it at cleanup) and a libpq DSN."""
    container = PostgresContainer(image, driver=None)
    container.start()
    return container, container.get_connection_url()


def reset(dsn: str) -> None:
    """Drop and recreate every table, then load the seed customers."""
    with psycopg.connect(dsn, autocommit=True) as conn:
        for name in ("schema.sql", "seed.sql"):
            conn.execute((SQL_DIR / name).read_text())


def copy_booking(dsn: str, booking_id: str, new_booking_id: str) -> None:
    """Copy one booking under a new booking ID. The copy has the same flight facts, so it gets
    the same outcome. run_approach uses one copy per trial, so trials can run at the same time
    without seeing each other's citations or resolutions."""
    with psycopg.connect(dsn) as conn:
        conn.execute("""
            INSERT INTO bookings
            SELECT %s, name, flight, origin, destination, disruption, delay_minutes
            FROM bookings WHERE booking_id = %s""", (new_booking_id, booking_id))


def query(dsn: str, sql: str, params: Any = None) -> list[dict[str, Any]]:
    """Run one statement in its own transaction. Returns rows as dicts ([] if none)."""
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        cur = conn.execute(sql, params)
        return cur.fetchall() if cur.description else []


def set_approach(dsn: str, approach: str) -> None:
    """Switch the approach the server uses. The server reads it on every call, so no restart."""
    if approach not in APPROACHES:
        raise ValueError(f"approach must be one of {APPROACHES}, got {approach!r}")
    query(dsn, "UPDATE settings SET approach = %s", (approach,))


def print_table(rows: list[dict[str, Any]]) -> None:
    """Print rows as an aligned plain-text table."""
    if not rows:
        print("(no rows)")
        return
    cols = list(rows[0])
    cells = [[("" if r[c] is None else str(r[c])) for c in cols] for r in rows]
    widths = [max(len(c), *(len(row[i]) for row in cells)) for i, c in enumerate(cols)]
    print("  ".join(c.ljust(w) for c, w in zip(cols, widths)))
    print("  ".join("-" * w for w in widths))
    for row in cells:
        print("  ".join(v.ljust(w) for v, w in zip(row, widths)))


def markdown_table(rows: list[dict[str, Any]]) -> str:
    """Rows as Markdown table text, ready to paste into an article. Columns are padded so the
    text lines up when printed."""
    cols = list(rows[0])

    def cell(value) -> str:
        """One value as Markdown table text."""
        return "" if value is None else str(value).replace("|", r"\|")

    cells = [[cell(row[c]) for c in cols] for row in rows]
    widths = [max(len(c), 3, *(len(r[i]) for r in cells)) for i, c in enumerate(cols)]

    def line(values) -> str:
        """One table row, padded to the column widths."""
        return "| " + " | ".join(v.ljust(w) for v, w in zip(values, widths)) + " |"

    return "\n".join([line(cols), line("-" * w for w in widths)] + [line(r) for r in cells])


def print_markdown_table(rows: list[dict[str, Any]]) -> None:
    """Print rows as Markdown table text, so the notebook output can be copied into an article
    as it is."""
    if not rows:
        print("(no rows)")
        return
    print(markdown_table(rows))


def bookings(dsn: str) -> list[dict[str, Any]]:
    """Every booking, all columns: who the Netomi agent will talk to, and what the records say
    about their flight."""
    return query(dsn, "SELECT * FROM bookings ORDER BY booking_id")
