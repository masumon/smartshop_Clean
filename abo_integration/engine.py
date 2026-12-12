"""ABO sync engine (Step 9): explicit push only, never polling.

There is deliberately NO thread, timer, scheduler or poll loop here.
Summaries move only when someone/something explicitly calls
:meth:`AboSyncEngine.push_once` (e.g. day-end, or the owner pressing
"send now" in a later UI step). Guards, in order, before any network:

1. Kill switch (env ``ABO_SYNC_KILL_SWITCH=1``, the ``abo_control``
   flag, or the Step 8 sync kill switch) — stops everything at once.
2. Configuration/approval — unconfigured or test-mode-without-fake
   transport honestly returns ``connection_pending``; queued work is
   kept, never marked sent, never dropped.
3. Rate limit — at most one push per ``min_push_interval_seconds``.
4. Volume caps — batch item/byte caps and a daily byte cap with
   auto-stop; usage is visible in :meth:`status`.

A failure here can never break a sale: every public method returns a
dict and enqueueing never sends synchronously.
"""

import logging
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import settings
from abo_integration import queue
from abo_integration.client import AboClient, build_batch_payload, payload_sizes
from abo_integration.config import AboConfig
from cloud_sync import kill_switch as sync_kill_switch

logger = logging.getLogger(__name__)

KILL_CONTROL_KEY = "abo_kill_switch"
KILL_ENV_VAR = "ABO_SYNC_KILL_SWITCH"

_STAT_SENT = "abo_total_sent"
_STAT_BYTES = "abo_total_bytes_gzip"
_STAT_LAST_PUSH = "abo_last_push_at"
_STAT_DAY = "abo_bytes_day"          # "YYYY-MM-DD:<bytes>" for daily cap

_MSG_DISABLED = "ABO সিঙ্ক বন্ধ / ABO sync disabled by kill switch"
_MSG_PENDING = ("সংযোগ বাকি / Connection pending: ABO connection is not "
                "configured/approved yet — summaries are queued locally")


def _utcnow():
    return datetime.now(timezone.utc)


class AboSyncEngine:
    """``local_db_path`` defaults to the shop DB; ``config`` defaults to
    env (test mode, unconfigured); ``transport`` is the injectable fake
    used in tests. ``clock`` is injectable for rate-limit tests."""

    def __init__(self, local_db_path=None, config=None, transport=None,
                 clock=None):
        self.local_db_path = (Path(local_db_path) if local_db_path is not None
                              else Path(settings.DATABASE_PATH))
        self.config = config if config is not None else AboConfig.from_env()
        self.client = AboClient(self.config, transport=transport)
        self._clock = clock or _utcnow
        self._conn = None

    # -- connection --------------------------------------------------------
    def _connect(self):
        if self._conn is None:
            self._conn = sqlite3.connect(str(self.local_db_path),
                                         timeout=30.0,
                                         check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            try:
                self._conn.execute("PRAGMA busy_timeout = 30000")
            except sqlite3.Error:
                pass
            queue.ensure_tables(self._conn)
        return self._conn

    def close(self):
        if self._conn is not None:
            try:
                self._conn.close()
            except sqlite3.Error:
                pass
            self._conn = None

    # -- kill switch ---------------------------------------------------------
    def set_kill_switch(self, on):
        queue.set_control(self._connect(), KILL_CONTROL_KEY,
                          "1" if on else "0")

    def is_kill_switch_on(self, conn=None):
        if os.environ.get(KILL_ENV_VAR, "").strip() == "1":
            return True
        conn = conn if conn is not None else self._connect()
        if queue.get_control(conn, KILL_CONTROL_KEY, "0") == "1":
            return True
        # The Step 8 master sync kill switch stops ABO pushes too.
        # Read it without creating Step 8 tables: this layer stays
        # fully separate and must not mutate the sync layer's schema.
        if os.environ.get(sync_kill_switch.ENV_VAR, "").strip() == "1":
            return True
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table'"
            " AND name='sync_control'").fetchone()
        if not exists:
            return False
        row = conn.execute(
            "SELECT value FROM sync_control WHERE key = ?",
            (sync_kill_switch.CONTROL_KEY,)).fetchone()
        return bool(row) and row[0] == "1"

    # -- enqueue (never sends) ---------------------------------------------
    def enqueue_summary(self, kind, data):
        """Queue one summary for a later explicit push. Never raises."""
        try:
            conn = self._connect()
            if self.is_kill_switch_on(conn):
                return {"success": False, "status": "sync_disabled",
                        "message": _MSG_DISABLED}
            row, created = queue.enqueue_summary(conn, kind, data)
            return {"success": True,
                    "status": "queued" if created else "duplicate",
                    "message": ("Queued for ABO" if created
                                else "Identical summary already queued"),
                    "idempotency_key": row["idempotency_key"],
                    "outbox_id": row["id"]}
        except ValueError as exc:  # invalid / non-summary payload
            return {"success": False, "status": "invalid_summary",
                    "message": str(exc)}
        except Exception as exc:  # must never break a sale/day-end
            logger.warning("ABO enqueue failed (kept locally): %s", exc)
            return {"success": False, "status": "error",
                    "message": "Could not queue ABO summary: %s" % exc}

    # -- push (explicit call only; no polling anywhere) ----------------------
    def push_once(self):
        """Send one delta batch of due summaries. Never raises."""
        try:
            conn = self._connect()
        except Exception as exc:
            return {"success": False, "status": "error",
                    "message": "ABO push failed: cannot open local DB: %s" % exc,
                    "sent": 0, "failed": 0, "pending": 0}
        try:
            status = queue.get_status(conn)
            if self.is_kill_switch_on(conn):
                return {"success": False, "status": "sync_disabled",
                        "message": _MSG_DISABLED, "sent": 0, "failed": 0,
                        "pending": status["pending"]}
            due = queue.fetch_due(conn, limit=self.config.max_batch_items,
                                  now=self._clock())
            if not due:
                return {"success": True, "status": "ok",
                        "message": "Nothing to send to ABO",
                        "sent": 0, "failed": 0, "pending": 0}
            if not self.config.is_configured:
                return {"success": False, "status": "connection_pending",
                        "message": _MSG_PENDING, "sent": 0, "failed": 0,
                        "pending": status["pending"],
                        "missing_for_live": self.config.missing_for_live()}
            limited = self._rate_limit_check(conn)
            if limited:
                return dict(limited, pending=status["pending"])
            due = self._fit_batch_bytes(due)
            if not due:
                return {"success": False, "status": "batch_too_large",
                        "message": "Single summary exceeds ABO batch byte cap",
                        "sent": 0, "failed": 0, "pending": status["pending"]}
            result = self.client.push_batch(due)
            if result["status"] == "connection_pending":
                # Not a failure of the summaries: keep them pending,
                # do not burn retry attempts, do not fake success.
                return {"success": False, "status": "connection_pending",
                        "message": result["message"], "sent": 0, "failed": 0,
                        "pending": status["pending"]}
            sent_keys = set(result.get("sent") or [])
            failed_map = {f["key"]: f["error"]
                          for f in (result.get("failed") or [])}
            for row in due:
                key = row["idempotency_key"]
                if key in sent_keys:
                    queue.mark_sent(conn, key, batch_id=result.get("batch_id"),
                                    now=self._clock().isoformat())
                else:
                    queue.mark_failed(conn, key,
                                      failed_map.get(key, "no result"),
                                      now=self._clock().isoformat())
            self._record_push(conn, len(sent_keys),
                              result.get("bytes_gzip") or 0)
            after = queue.get_status(conn)
            return {"success": result["success"], "status": result["status"],
                    "message": result["message"],
                    "sent": len(sent_keys), "failed": len(failed_map),
                    "pending": after["pending"], "dead": after["dead"],
                    "batch_id": result.get("batch_id"),
                    "bytes_raw": result.get("bytes_raw"),
                    "bytes_gzip": result.get("bytes_gzip")}
        except Exception as exc:  # never raise into a caller
            logger.warning("ABO push failed (local data kept): %s", exc)
            return {"success": False, "status": "error",
                    "message": "ABO push failed: %s" % exc,
                    "sent": 0, "failed": 0, "pending": 0}

    def _rate_limit_check(self, conn):
        now = self._clock()
        last = queue.get_control(conn, _STAT_LAST_PUSH)
        if last and self.config.min_push_interval_seconds > 0:
            try:
                elapsed = (now - datetime.fromisoformat(last)).total_seconds()
            except ValueError:
                elapsed = None
            if elapsed is not None and elapsed < \
                    self.config.min_push_interval_seconds:
                return {"success": False, "status": "rate_limited",
                        "message": "ABO push rate limit: wait %ds"
                                   % int(self.config.min_push_interval_seconds
                                         - elapsed),
                        "sent": 0, "failed": 0}
        day_bytes = self._today_bytes(conn, now)
        if day_bytes >= self.config.daily_byte_cap:
            return {"success": False, "status": "daily_cap_reached",
                    "message": "ABO daily volume cap reached (%d bytes); "
                               "auto-stopped until tomorrow" % day_bytes,
                    "sent": 0, "failed": 0}
        return None

    def _fit_batch_bytes(self, due):
        """Trim the batch (oldest first kept) to the byte cap."""
        kept = []
        for row in due:
            trial = kept + [row]
            _raw, gz = payload_sizes(build_batch_payload(trial))
            if gz > self.config.max_batch_bytes and kept:
                break
            if gz > self.config.max_batch_bytes and not kept:
                return []
            kept = trial
        return kept

    def _today_bytes(self, conn, now):
        raw = queue.get_control(conn, _STAT_DAY, "") or ""
        day, _, amount = raw.partition(":")
        if day != now.date().isoformat():
            return 0
        try:
            return int(amount)
        except ValueError:
            return 0

    def _record_push(self, conn, sent_count, gzip_bytes):
        now = self._clock()
        total_sent = int(queue.get_control(conn, _STAT_SENT, "0") or 0)
        total_bytes = int(queue.get_control(conn, _STAT_BYTES, "0") or 0)
        queue.set_control(conn, _STAT_SENT, total_sent + sent_count)
        queue.set_control(conn, _STAT_BYTES, total_bytes + gzip_bytes)
        queue.set_control(conn, _STAT_LAST_PUSH, now.isoformat())
        queue.set_control(conn, _STAT_DAY, "%s:%d" % (
            now.date().isoformat(), self._today_bytes(conn, now) + gzip_bytes))

    # -- rollback --------------------------------------------------------------
    def rollback(self, key=None, reason="owner rollback"):
        """Roll back ABO summaries.

        No key: cancel everything still queued. With a key: cancel it
        if queued, or queue a retraction if already sent.
        """
        try:
            conn = self._connect()
            if key is None:
                count = queue.rollback_pending(conn)
                return {"success": True, "status": "rolled_back",
                        "message": "%d queued ABO summary(ies) cancelled"
                                   % count, "count": count}
            row = queue.get_by_key(conn, key)
            if row is None:
                return {"success": False, "status": "not_found",
                        "message": "No ABO summary with that key", "count": 0}
            if row["status"] == queue.STATUS_SENT:
                retraction, created = queue.rollback_sent(conn, key, reason)
                return {"success": True, "status": "retraction_queued",
                        "message": "Retraction queued for sent summary",
                        "count": 1 if created else 0,
                        "idempotency_key": retraction["idempotency_key"]}
            count = queue.rollback_pending(conn, key)
            return {"success": True, "status": "rolled_back",
                    "message": "Queued ABO summary cancelled", "count": count}
        except Exception as exc:
            return {"success": False, "status": "error",
                    "message": "ABO rollback failed: %s" % exc, "count": 0}

    # -- status / activation ---------------------------------------------------
    def status(self):
        try:
            conn = self._connect()
            result = queue.get_status(conn)
            now = self._clock()
            result.update({
                "success": True,
                "kill_switch": self.is_kill_switch_on(conn),
                "config": self.config.status_dict(),
                "stats": {
                    "total_sent": int(queue.get_control(
                        conn, _STAT_SENT, "0") or 0),
                    "total_bytes_gzip": int(queue.get_control(
                        conn, _STAT_BYTES, "0") or 0),
                    "today_bytes_gzip": self._today_bytes(conn, now),
                    "last_push_at": queue.get_control(conn, _STAT_LAST_PUSH),
                },
            })
            result["status"] = ("sync_disabled" if result["kill_switch"]
                                else "ok" if self.config.is_configured
                                else "connection_pending")
            return result
        except Exception as exc:
            return {"success": False, "status": "error",
                    "message": "Cannot read ABO status: %s" % exc}

    def activation_checklist(self):
        """Ready-to-activate report: exactly what the owner must still
        provide/approve before any live ABO connection (Step 9 gate)."""
        missing = self.config.missing_for_live()
        return {
            "ready_for_live": not missing,
            "missing": missing,
            "next_steps": [
                "Provide the separate ABO-side summary endpoint URL "
                "(ABO_SYNC_BASE_URL, https) — never the ABO main DB",
                "Provide the endpoint token (ABO_SYNC_TOKEN) via env/"
                "secret store, not in code or chat",
                "Run test-mode push against the test endpoint and "
                "verify summaries + dedup + rollback there",
                "Owner approves live: ABO_SYNC_MODE=live and "
                "ABO_SYNC_LIVE_APPROVED=1",
                "Keep kill switch reachable; first live push is one "
                "explicit push_once(), watched, with rollback ready",
            ],
        }
