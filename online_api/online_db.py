"""POS's OWN separate online database (Step 7).

This module owns the schema of the POS's online database — a store that is
separate from BOTH the local offline POS database (database/smartshop.db)
and ABO Enterprise's database. The POS never touches ABO's database; this
online DB holds synced POS data and serves the owner/admin API.

Local/test use only: SQLite file via :func:`get_conn`. The schema lives in
online_api/migrations/v5_online.sql, written to run unchanged on PostgreSQL
(the real online DB) and on SQLite (tests here). No deployment, no live DB,
no network in this module.

Money: all money columns are NUMERIC(12,2) and all arithmetic goes through
core.money (Decimal, quantized to BDT 2dp) at the boundary — never floats.
"""
import sqlite3
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import bcrypt

from core.money import quantize_bdt, to_db_money, to_decimal

__all__ = [
    "API_ROLES",
    "SCHEMA_PATH",
    "get_conn",
    "init_online_db",
    "seed_api_user",
    "verify_api_user",
    "recompute_dashboard_summary",
    "get_dashboard_summary",
]

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "online_api" / "migrations" / "v5_online.sql"

BUSY_TIMEOUT_MS = 5000
API_ROLES = ("owner", "admin", "manager", "viewer")

# dashboard_summary counts only sales in this status as real sales.
_COMPLETED = "completed"


def get_conn(path):
    """Open a connection to the online DB file.

    sqlite3, Row factory, foreign_keys ON, WAL journal, busy timeout.
    The caller owns the connection (close it when done).
    """
    conn = sqlite3.connect(str(path), timeout=30.0)
    conn.row_factory = sqlite3.Row
    row = conn.execute("PRAGMA journal_mode = WAL").fetchone()
    if row and str(row[0]).lower() != "wal":
        # :memory: databases report 'memory'; file DBs must be WAL.
        if str(path) != ":memory:":
            raise RuntimeError(f"Could not enable WAL journal mode: {row[0]}")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def _split_statements(sql_content):
    """Split SQL using sqlite3.complete_statement (handles ';' in strings
    and the BEGIN...END bodies of triggers)."""
    statements, buffer = [], ""
    for line in sql_content.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            if buffer.strip():
                statements.append(buffer.strip())
            buffer = ""
    if buffer.strip():
        statements.append(buffer.strip())
    result = []
    for statement in statements:
        code = "\n".join(
            ln for ln in statement.splitlines()
            if ln.strip() and not ln.strip().startswith("--")
        ).strip()
        if code:
            result.append(statement)
    return result


def init_online_db(path):
    """Create the online schema idempotently.

    Applies online_api/migrations/v5_online.sql (CREATE TABLE / INDEX /
    TRIGGER ... IF NOT EXISTS throughout). Safe to call repeatedly: a
    second call changes nothing and raises nothing. Returns the open
    connection; the caller owns it.
    """
    sql_content = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = get_conn(path)
    try:
        for statement in _split_statements(sql_content):
            conn.execute(statement)
        conn.commit()
    except Exception:
        conn.rollback()
        conn.close()
        raise
    return conn


def seed_api_user(path, username, password, role):
    """Create or update an api_users account with a bcrypt-hashed password.

    ``role`` must be one of API_ROLES. If ``username`` already exists its
    password hash and role are replaced (re-seeding is how the owner rotates
    a password). Plaintext passwords are never stored. Returns the user id.
    """
    if role not in API_ROLES:
        raise ValueError(f"Invalid api role: {role!r} (expected one of {API_ROLES})")
    if not username:
        raise ValueError("username must not be empty")
    if not password:
        raise ValueError("password must not be empty")
    password_hash = bcrypt.hashpw(
        password.encode("utf-8"), bcrypt.gensalt()
    ).decode("utf-8")
    conn = get_conn(path)
    try:
        row = conn.execute(
            "SELECT id FROM api_users WHERE username = ?", (username,)
        ).fetchone()
        if row is None:
            cursor = conn.execute(
                "INSERT INTO api_users (username, password_hash, role)"
                " VALUES (?, ?, ?)",
                (username, password_hash, role),
            )
            user_id = cursor.lastrowid
        else:
            user_id = row["id"]
            conn.execute(
                "UPDATE api_users SET password_hash = ?, role = ?"
                " WHERE id = ?",
                (password_hash, role, user_id),
            )
        conn.commit()
        return user_id
    finally:
        conn.close()


def verify_api_user(conn, username, password):
    """Check ``username``/``password`` against the stored bcrypt hash.

    Returns False for unknown users, inactive users and wrong passwords.
    Only the boolean result leaves this function — never the hash.
    """
    row = conn.execute(
        "SELECT password_hash, is_active FROM api_users WHERE username = ?",
        (username,),
    ).fetchone()
    if row is None or not row["is_active"]:
        return False
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"), row["password_hash"].encode("utf-8")
        )
    except (ValueError, TypeError):
        return False


def _validate_date(date_str):
    """Validate a 'YYYY-MM-DD' date string; return it unchanged or raise."""
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid date (expected YYYY-MM-DD): {date_str!r}") from exc
    return date_str


def recompute_dashboard_summary(conn, date_str):
    """Rebuild the dashboard_summary row for ``date_str`` from real rows.

    Definition (mirrors the v5_online.sql header comment):
      total_sales     = SUM(total_amount) of completed sales that day.
      total_orders    = COUNT of completed sales that day.
      total_profit    = SUM over that day's sale_items of
                        (unit_price - products.purchase_price) * quantity
                        - item discount. NOTE: this uses the product's
                        CURRENT purchase_price, because the online schema
                        does not snapshot cost per sale line; it is an
                        approximation when purchase prices change.
      low_stock_count = active products with stock_quantity <=
                        low_stock_alert (snapshot at recompute time).
      due_total       = SUM(due_amount) still outstanding across ALL sales
                        (cumulative, not just that day).
    Upserts the row (INSERT ... ON CONFLICT(date) DO UPDATE) and commits.
    Returns the stored row as a dict with Decimal money values.
    """
    date_str = _validate_date(date_str)

    sales_row = conn.execute(
        """
        SELECT COALESCE(SUM(total_amount), 0) AS total_sales,
               COUNT(*) AS total_orders
          FROM sales
         WHERE date(created_at) = ? AND status = ?
        """,
        (date_str, _COMPLETED),
    ).fetchone()

    profit_row = conn.execute(
        """
        SELECT COALESCE(SUM(
            (si.unit_price - p.purchase_price) * si.quantity
            - si.discount
        ), 0) AS total_profit
          FROM sale_items si
          JOIN sales s ON s.id = si.sale_id
          JOIN products p ON p.id = si.product_id
         WHERE date(s.created_at) = ? AND s.status = ?
        """,
        (date_str, _COMPLETED),
    ).fetchone()

    low_stock_row = conn.execute(
        """
        SELECT COUNT(*) AS low_stock_count
          FROM products
         WHERE is_active = 1 AND stock_quantity <= low_stock_alert
        """
    ).fetchone()

    due_row = conn.execute(
        """
        SELECT COALESCE(SUM(due_amount), 0) AS due_total
          FROM sales
         WHERE due_amount > 0 AND status = ?
        """,
        (_COMPLETED,),
    ).fetchone()

    summary = {
        "date": date_str,
        "total_sales": quantize_bdt(to_decimal(sales_row["total_sales"])),
        "total_orders": int(sales_row["total_orders"]),
        "total_profit": quantize_bdt(to_decimal(profit_row["total_profit"])),
        "low_stock_count": int(low_stock_row["low_stock_count"]),
        "due_total": quantize_bdt(to_decimal(due_row["due_total"])),
    }
    conn.execute(
        """
        INSERT INTO dashboard_summary
            (date, total_sales, total_orders, total_profit,
             low_stock_count, due_total, computed_at)
        VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(date) DO UPDATE SET
            total_sales = excluded.total_sales,
            total_orders = excluded.total_orders,
            total_profit = excluded.total_profit,
            low_stock_count = excluded.low_stock_count,
            due_total = excluded.due_total,
            computed_at = CURRENT_TIMESTAMP
        """,
        (
            summary["date"],
            to_db_money(summary["total_sales"]),
            summary["total_orders"],
            to_db_money(summary["total_profit"]),
            summary["low_stock_count"],
            to_db_money(summary["due_total"]),
        ),
    )
    conn.commit()
    return summary


def get_dashboard_summary(conn, date_str):
    """Read the precomputed dashboard_summary row for ``date_str``.

    Returns a dict with Decimal money values, or None if the date was
    never recomputed.
    """
    date_str = _validate_date(date_str)
    row = conn.execute(
        "SELECT * FROM dashboard_summary WHERE date = ?", (date_str,)
    ).fetchone()
    if row is None:
        return None
    return {
        "date": row["date"],
        "total_sales": quantize_bdt(to_decimal(row["total_sales"])),
        "total_orders": int(row["total_orders"]),
        "total_profit": quantize_bdt(to_decimal(row["total_profit"])),
        "low_stock_count": int(row["low_stock_count"]),
        "due_total": quantize_bdt(to_decimal(row["due_total"])),
        "computed_at": row["computed_at"],
    }
