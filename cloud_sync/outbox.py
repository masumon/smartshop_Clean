"""Sync outbox (Step 8).

Offline-first sync queue. The POS writes every syncable change into the
local ``sync_outbox`` table and keeps selling; a separate engine run drains
the outbox to the online POS database/API when the network is available.

Rules the outbox enforces:

* Idempotent enqueue — the same ``idempotency_key`` is stored once, so a
  retried sale-sync call never creates a duplicate row.
* Delta only — only ``pending`` rows and ``failed`` rows whose
  ``next_retry_at`` has passed are ever sent.
* Bounded retries — exponential backoff, 5 attempts, then ``dead`` (kept
  for inspection, never silently dropped).
* Sync never raises into a sale flow; callers only ever see dicts.

``sync_control`` is a small key/value table shared with the kill switch
and the volume/cost stats (see cloud_sync.kill_switch and
cloud_sync.sync_engine).
"""

import json
import logging
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
BACKOFF_BASE_SECONDS = 60
BACKOFF_MAX_SECONDS = 3600

STATUS_PENDING = "pending"
STATUS_SENT = "sent"
STATUS_FAILED = "failed"
STATUS_DEAD = "dead"

_OUTBOX_SQL = """
    CREATE TABLE IF NOT EXISTS sync_outbox (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        idempotency_key TEXT UNIQUE,
        entity_type TEXT NOT NULL,
        entity_id TEXT,
        payload_json TEXT NOT NULL DEFAULT '{}',
        status TEXT NOT NULL DEFAULT 'pending',
        attempts INTEGER NOT NULL DEFAULT 0,
        next_retry_at TEXT,
        last_error TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
"""

_CONTROL_SQL = """
    CREATE TABLE IF NOT EXISTS sync_control (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL DEFAULT ''
    )
"""


def utcnow_iso():
    """Current UTC time as an ISO string (lexicographically sortable)."""
    return datetime.now(timezone.utc).isoformat()


def ensure_outbox_table(conn):
    """Create ``sync_outbox`` and ``sync_control`` if missing (idempotent)."""
    conn.execute(_OUTBOX_SQL)
    conn.execute(_CONTROL_SQL)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_sync_outbox_due"
        " ON sync_outbox(status, next_retry_at, created_at)"
    )
    conn.commit()


def backoff_seconds(attempts):
    """Exponential backoff for the next retry: 60s, 120s, 240s, ... capped."""
    return min(BACKOFF_MAX_SECONDS, BACKOFF_BASE_SECONDS * (2 ** max(0, attempts)))


def _row_to_dict(row):
    if row is None:
        return None
    if isinstance(row, sqlite3.Row):
        return dict(row)
    return row


def enqueue(conn, entity_type, entity_id, payload, idempotency_key=None):
    """Queue one change for sync.

    Dedupes on ``idempotency_key``: when a row with that key already
    exists the existing row is returned unchanged and no duplicate is
    created. When no key is given a random one is generated.

    Returns the outbox row as a dict.
    """
    ensure_outbox_table(conn)
    key = idempotency_key or uuid.uuid4().hex
    existing = conn.execute(
        "SELECT * FROM sync_outbox WHERE idempotency_key = ?", (key,)
    ).fetchone()
    if existing is not None:
        return _row_to_dict(existing)
    now = utcnow_iso()
    payload_json = json.dumps(payload, default=str, ensure_ascii=False)
    cur = conn.execute(
        "INSERT INTO sync_outbox"
        " (idempotency_key, entity_type, entity_id, payload_json,"
        "  status, attempts, next_retry_at, last_error, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, 'pending', 0, NULL, NULL, ?, ?)",
        (key, entity_type, str(entity_id) if entity_id is not None else None,
         payload_json, now, now),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM sync_outbox WHERE id = ?", (cur.lastrowid,)
    ).fetchone()
    return _row_to_dict(row)


def fetch_due(conn, limit=50, now=None):
    """Rows ready to send: pending, or failed with ``next_retry_at`` passed.

    Ordered oldest-first so the queue drains in the order work happened.
    ``now`` may be an ISO string or a datetime; defaults to current UTC.
    """
    ensure_outbox_table(conn)
    if now is None:
        now = utcnow_iso()
    elif isinstance(now, datetime):
        now = now.isoformat()
    rows = conn.execute(
        "SELECT * FROM sync_outbox WHERE"
        " status = 'pending'"
        " OR (status = 'failed' AND next_retry_at IS NOT NULL"
        "     AND next_retry_at <= ?)"
        " ORDER BY created_at ASC, id ASC LIMIT ?",
        (now, limit),
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def mark_sent(conn, key, now=None):
    """Mark an outbox row sent (by idempotency key). Returns True if found."""
    now = now or utcnow_iso()
    cur = conn.execute(
        "UPDATE sync_outbox SET status = 'sent', last_error = NULL,"
        " updated_at = ? WHERE idempotency_key = ?",
        (now, key),
    )
    conn.commit()
    return cur.rowcount > 0


def mark_failed(conn, key, error, backoff_seconds=None, now=None):
    """Record a failed send with exponential backoff.

    ``attempts`` increments; at ``MAX_ATTEMPTS`` the row becomes ``dead``
    (kept for inspection, never retried automatically). Otherwise the row
    stays ``failed`` with ``next_retry_at`` = now + backoff. When
    ``backoff_seconds`` is omitted it is computed from the new attempt
    count. Returns the updated row dict, or None when the key is unknown.
    """
    now = now or utcnow_iso()
    row = conn.execute(
        "SELECT * FROM sync_outbox WHERE idempotency_key = ?", (key,)
    ).fetchone()
    if row is None:
        return None
    row = _row_to_dict(row)
    attempts = int(row["attempts"]) + 1
    if attempts >= MAX_ATTEMPTS:
        status = STATUS_DEAD
        next_retry = None
    else:
        status = STATUS_FAILED
        delay = (backoff_seconds if backoff_seconds is not None
                 else globals()["backoff_seconds"](attempts - 1))
        base = datetime.fromisoformat(now)
        next_retry = (base + timedelta(seconds=delay)).isoformat()
    conn.execute(
        "UPDATE sync_outbox SET status = ?, attempts = ?,"
        " next_retry_at = ?, last_error = ?, updated_at = ?"
        " WHERE idempotency_key = ?",
        (status, attempts, next_retry, str(error)[:500], now, key),
    )
    conn.commit()
    updated = conn.execute(
        "SELECT * FROM sync_outbox WHERE idempotency_key = ?", (key,)
    ).fetchone()
    return _row_to_dict(updated)


def get_status(conn):
    """Outbox counts by status, oldest pending row, and the last error."""
    ensure_outbox_table(conn)
    counts = {"pending": 0, "sent": 0, "failed": 0, "dead": 0}
    for row in conn.execute(
        "SELECT status, COUNT(*) AS n FROM sync_outbox GROUP BY status"
    ).fetchall():
        counts[row["status"]] = int(row["n"])
    oldest = conn.execute(
        "SELECT * FROM sync_outbox WHERE status = 'pending'"
        " ORDER BY created_at ASC, id ASC LIMIT 1"
    ).fetchone()
    last_err = conn.execute(
        "SELECT last_error FROM sync_outbox WHERE last_error IS NOT NULL"
        " ORDER BY updated_at DESC, id DESC LIMIT 1"
    ).fetchone()
    return {
        "counts": counts,
        "pending": counts["pending"],
        "sent": counts["sent"],
        "failed": counts["failed"],
        "dead": counts["dead"],
        "oldest_pending": _row_to_dict(oldest),
        "last_error": last_err["last_error"] if last_err else None,
    }


def get_control(conn, key, default=None):
    """Read one ``sync_control`` value (None when absent)."""
    ensure_outbox_table(conn)
    row = conn.execute(
        "SELECT value FROM sync_control WHERE key = ?", (key,)
    ).fetchone()
    return row["value"] if row is not None else default


def set_control(conn, key, value):
    """Write one ``sync_control`` value (upsert)."""
    ensure_outbox_table(conn)
    conn.execute(
        "INSERT INTO sync_control (key, value) VALUES (?, ?)"
        " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, str(value)),
    )
    conn.commit()
