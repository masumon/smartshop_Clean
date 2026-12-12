"""Audit-log foundation for SmartShop POS.

``record_audit`` is best-effort by design: auditing must never break the
business operation that triggered it, so it never raises into the caller.
It returns ``True`` when the row was written and ``False`` otherwise.

The ``audit_log`` table is created by ``db.DatabaseManager.init_database``
(Step 3 migration); ``record_audit`` also creates it if missing so it works
against an older database file. ``user_id`` deliberately has no foreign key:
audit rows must survive user deletion, and a stale id must not fail the write.
"""
import json
import logging
import sqlite3

logger = logging.getLogger(__name__)

AUDIT_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    action TEXT NOT NULL,
    entity TEXT,
    entity_id TEXT,
    details TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
)
"""

__all__ = ["AUDIT_TABLE_SQL", "ensure_audit_table", "record_audit"]


def _connection_from(db):
    """Return (connection, owned_by_manager) for supported db objects."""
    if isinstance(db, sqlite3.Connection):
        return db, False
    get_connection = getattr(db, "get_connection", None)
    if callable(get_connection):
        return get_connection(), True
    # A cursor: use its connection.
    connection = getattr(db, "connection", None)
    if isinstance(connection, sqlite3.Connection):
        return connection, False
    raise TypeError("db must be a DatabaseManager, sqlite3.Connection or cursor")


def ensure_audit_table(db):
    """Create audit_log if missing. Returns True on success, never raises."""
    try:
        conn, _ = _connection_from(db)
        conn.execute(AUDIT_TABLE_SQL)
        return True
    except Exception as exc:  # best-effort foundation
        logger.warning("Could not ensure audit_log table: %s", exc)
        return False


def record_audit(db, user_id, action, entity, entity_id=None, details=None):
    """Write one audit row. Never raises; returns True iff written.

    ``details`` may be a dict/list (stored as JSON), a string (stored as-is)
    or None. ``entity_id`` is stored as TEXT so int/str ids both work.
    If the caller already has an open transaction on a raw connection, the
    audit row joins it (atomic with the audited change); otherwise this
    commits so the row is durable.
    """
    try:
        if not action:
            return False
        if details is None or isinstance(details, str):
            details_text = details
        else:
            details_text = json.dumps(details, ensure_ascii=False, default=str)
        conn, _managed = _connection_from(db)
        was_in_transaction = conn.in_transaction
        conn.execute(AUDIT_TABLE_SQL)
        conn.execute(
            "INSERT INTO audit_log (user_id, action, entity, entity_id, details)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                user_id,
                str(action),
                None if entity is None else str(entity),
                None if entity_id is None else str(entity_id),
                details_text,
            ),
        )
        if not was_in_transaction:
            conn.commit()
        return True
    except Exception as exc:  # auditing must never break the caller
        logger.warning("record_audit failed (action=%r): %s", action, exc)
        return False
