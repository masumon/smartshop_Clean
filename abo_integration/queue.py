"""ABO summary queue (Step 9) — separate tables, rollback-able.

Lives in the local POS database but in its OWN tables
(``abo_outbox`` / ``abo_control``), fully separate from the Step 8
``sync_outbox`` and from any ABO database (which this layer never
touches directly). Deleting/rolling back this layer cannot affect
sales, stock, or the online-POS sync.

Rules:

* Dedup — deterministic idempotency key per summary content; the same
  summary enqueued twice is stored once.
* Supersede — a corrected summary for the same kind+period replaces a
  still-pending older one (delta only: ABO never gets stale numbers
  followed by corrections it must reconcile).
* Bounded retries with backoff, then ``dead`` (kept, never dropped).
* Rollback — pending rows can be cancelled (``rolled_back``); an
  already-sent summary is rolled back by queueing a ``retraction``
  summary, never by deleting history.
"""

import json
import sqlite3
from datetime import datetime, timedelta

from cloud_sync.outbox import backoff_seconds, utcnow_iso
from abo_integration.summaries import (
    build_summary, canonical_json, summary_idempotency_key)

MAX_ATTEMPTS = 5

STATUS_PENDING = "pending"
STATUS_SENT = "sent"
STATUS_FAILED = "failed"
STATUS_DEAD = "dead"
STATUS_SUPERSEDED = "superseded"
STATUS_ROLLED_BACK = "rolled_back"

_OUTBOX_SQL = """
    CREATE TABLE IF NOT EXISTS abo_outbox (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        idempotency_key TEXT UNIQUE NOT NULL,
        kind TEXT NOT NULL,
        period_date TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        attempts INTEGER NOT NULL DEFAULT 0,
        next_retry_at TEXT,
        last_error TEXT,
        batch_id TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        sent_at TEXT
    )
"""

_CONTROL_SQL = """
    CREATE TABLE IF NOT EXISTS abo_control (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL DEFAULT ''
    )
"""


def ensure_tables(conn):
    conn.execute(_OUTBOX_SQL)
    conn.execute(_CONTROL_SQL)
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_abo_outbox_due"
        " ON abo_outbox(status, next_retry_at, created_at)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_abo_outbox_period"
        " ON abo_outbox(kind, period_date, status)")
    conn.commit()


def _row(row):
    if row is None:
        return None
    if isinstance(row, sqlite3.Row):
        return dict(row)
    # plain tuple fallback (caller forgot row_factory)
    cols = ["id", "idempotency_key", "kind", "period_date", "payload_json",
            "status", "attempts", "next_retry_at", "last_error", "batch_id",
            "created_at", "updated_at", "sent_at"]
    return dict(zip(cols, row))


def get_by_key(conn, key):
    ensure_tables(conn)
    return _row(conn.execute(
        "SELECT * FROM abo_outbox WHERE idempotency_key = ?",
        (key,)).fetchone())


def enqueue_summary(conn, kind, data):
    """Validate and queue one summary. Returns (row_dict, created_bool).

    ``created`` is False when the identical summary was already queued
    (dedup). A different summary for the same kind+period supersedes
    any still-pending/failed older one. Raises ``ValueError`` for
    invalid/non-summary payloads (nothing is queued then).
    """
    payload = build_summary(kind, data)
    key = summary_idempotency_key(kind, payload)
    ensure_tables(conn)
    existing = get_by_key(conn, key)
    if existing is not None:
        if existing["status"] in (STATUS_SUPERSEDED, STATUS_ROLLED_BACK):
            # Same content re-queued after rollback/supersede: revive it.
            now = utcnow_iso()
            conn.execute(
                "UPDATE abo_outbox SET status='pending', attempts=0,"
                " next_retry_at=NULL, last_error=NULL, batch_id=NULL,"
                " updated_at=? WHERE idempotency_key=?", (now, key))
            conn.commit()
            return get_by_key(conn, key), True
        return existing, False
    now = utcnow_iso()
    conn.execute(
        "UPDATE abo_outbox SET status='superseded', updated_at=?"
        " WHERE kind=? AND period_date=? AND status IN ('pending','failed')",
        (now, kind, payload["period_date"]))
    conn.execute(
        "INSERT INTO abo_outbox (idempotency_key, kind, period_date,"
        " payload_json, status, attempts, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, 'pending', 0, ?, ?)",
        (key, kind, payload["period_date"], canonical_json(payload), now, now))
    conn.commit()
    return get_by_key(conn, key), True


def fetch_due(conn, limit=20, now=None):
    """Delta only: pending rows + failed rows whose retry time passed."""
    ensure_tables(conn)
    if now is None:
        now = utcnow_iso()
    elif isinstance(now, datetime):
        now = now.isoformat()
    rows = conn.execute(
        "SELECT * FROM abo_outbox WHERE status='pending'"
        " OR (status='failed' AND next_retry_at IS NOT NULL"
        "     AND next_retry_at <= ?)"
        " ORDER BY created_at ASC, id ASC LIMIT ?",
        (now, int(limit))).fetchall()
    return [_row(r) for r in rows]


def mark_sent(conn, key, batch_id=None, now=None):
    now = now or utcnow_iso()
    cur = conn.execute(
        "UPDATE abo_outbox SET status='sent', last_error=NULL,"
        " batch_id=?, sent_at=?, updated_at=? WHERE idempotency_key=?",
        (batch_id, now, now, key))
    conn.commit()
    return cur.rowcount > 0


def mark_failed(conn, key, error, now=None):
    now = now or utcnow_iso()
    row = get_by_key(conn, key)
    if row is None:
        return None
    attempts = int(row["attempts"]) + 1
    if attempts >= MAX_ATTEMPTS:
        status, next_retry = STATUS_DEAD, None
    else:
        status = STATUS_FAILED
        base = datetime.fromisoformat(now)
        next_retry = (base + timedelta(
            seconds=backoff_seconds(attempts - 1))).isoformat()
    conn.execute(
        "UPDATE abo_outbox SET status=?, attempts=?, next_retry_at=?,"
        " last_error=?, updated_at=? WHERE idempotency_key=?",
        (status, attempts, next_retry, str(error)[:500], now, key))
    conn.commit()
    return get_by_key(conn, key)


def rollback_pending(conn, key=None):
    """Cancel queued-but-unsent summaries. Returns count rolled back.

    With ``key`` only that row; without, every pending/failed row.
    Sent rows are untouched (use :func:`rollback_sent` for those).
    """
    ensure_tables(conn)
    now = utcnow_iso()
    if key:
        cur = conn.execute(
            "UPDATE abo_outbox SET status='rolled_back', updated_at=?"
            " WHERE idempotency_key=? AND status IN ('pending','failed')",
            (now, key))
    else:
        cur = conn.execute(
            "UPDATE abo_outbox SET status='rolled_back', updated_at=?"
            " WHERE status IN ('pending','failed')", (now,))
    conn.commit()
    return cur.rowcount


def rollback_sent(conn, key, reason="owner rollback"):
    """Roll back an already-sent summary via a retraction summary.

    History is never deleted: a ``retraction`` summary referencing the
    original idempotency key is queued for the next push. Returns
    (retraction_row, created) or (None, False) if key unknown/not sent.
    """
    row = get_by_key(conn, key)
    if row is None or row["status"] != STATUS_SENT:
        return None, False
    return enqueue_summary(conn, "retraction", {
        "period_date": row["period_date"],
        "retracts_key": key,
        "retracts_kind": row["kind"],
        "reason": str(reason)[:200] or "owner rollback",
    })


def get_status(conn):
    ensure_tables(conn)
    counts = {s: 0 for s in (STATUS_PENDING, STATUS_SENT, STATUS_FAILED,
                             STATUS_DEAD, STATUS_SUPERSEDED,
                             STATUS_ROLLED_BACK)}
    for r in conn.execute(
            "SELECT status, COUNT(*) AS n FROM abo_outbox GROUP BY status"):
        r = dict(r) if isinstance(r, sqlite3.Row) else {"status": r[0], "n": r[1]}
        counts[r["status"]] = int(r["n"])
    last_err = conn.execute(
        "SELECT last_error FROM abo_outbox WHERE last_error IS NOT NULL"
        " ORDER BY updated_at DESC, id DESC LIMIT 1").fetchone()
    return {
        "counts": counts,
        "pending": counts[STATUS_PENDING],
        "sent": counts[STATUS_SENT],
        "failed": counts[STATUS_FAILED],
        "dead": counts[STATUS_DEAD],
        "last_error": (last_err[0] if last_err else None),
    }


def get_control(conn, key, default=None):
    ensure_tables(conn)
    row = conn.execute(
        "SELECT value FROM abo_control WHERE key = ?", (key,)).fetchone()
    return row[0] if row is not None else default


def set_control(conn, key, value):
    ensure_tables(conn)
    conn.execute(
        "INSERT INTO abo_control (key, value) VALUES (?, ?)"
        " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, str(value)))
    conn.commit()


def payload_of(row):
    return json.loads(row["payload_json"])
