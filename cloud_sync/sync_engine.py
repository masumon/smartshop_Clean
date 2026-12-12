"""Sync engine (Step 8): offline-first outbox sync.

The POS never waits for the network. Every syncable change is enqueued
into the local ``sync_outbox`` table (see cloud_sync.outbox) and the sale
finishes immediately. ``sync_data()`` later drains the outbox — delta
only, idempotent, with backoff and a kill switch — to the separate POS
online database/API.

Nothing here ever raises into a caller: every public method returns a
dict (``{'success': ..., 'status': ..., 'message': ...}``), and a sync
failure can never fail or undo a committed sale.
"""

import logging
import sqlite3
from pathlib import Path

import settings
from cloud_sync import kill_switch, outbox
from cloud_sync.online_client import OnlineClient

logger = logging.getLogger(__name__)

BATCH_ENDPOINT = "/sync/batch"

_MSG_DISABLED = "সিঙ্ক বন্ধ / Sync disabled by kill switch"
_MSG_PENDING = ("সংযোগ বাকি / Connection pending: online API is not"
                " configured yet — changes are queued locally")

_STAT_SENT = "sync_total_sent"
_STAT_BYTES = "sync_total_bytes_approx"
_STAT_LAST = "sync_last_sync_at"


class DataSyncEngine:
    """Drains the local outbox to the online POS API.

    ``local_db_path`` defaults to the shop database
    (``settings.DATABASE_PATH``); ``online_client`` defaults to None,
    which means "not connected yet" — work is queued and honestly
    reported as ``connection_pending`` until the owner connects the
    separate online database/API in a later step.
    """

    def __init__(self, local_db_path=None, online_client=None):
        self.local_db_path = (Path(local_db_path) if local_db_path is not None
                              else Path(settings.DATABASE_PATH))
        self.online_client = online_client
        self.enabled = online_client is not None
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
            outbox.ensure_outbox_table(self._conn)
        return self._conn

    def close(self):
        if self._conn is not None:
            try:
                self._conn.close()
            except sqlite3.Error:
                pass
            self._conn = None

    # -- main drain --------------------------------------------------------
    def sync_data(self, batch_size=50):
        """Send due outbox rows to the online API (delta only).

        Kill switch first, then only pending / retry-due rows, oldest
        first. Returns a summary dict and never raises.
        """
        try:
            conn = self._connect()
        except Exception as exc:
            logger.warning("Sync cannot open local DB: %s", exc)
            return {"success": False, "status": "error",
                    "message": "Sync failed: cannot open local database: %s" % exc,
                    "sent": 0, "failed": 0, "pending": 0, "dead": 0}
        try:
            if kill_switch.is_kill_switch_on(conn):
                return {"success": False, "status": "sync_disabled",
                        "message": _MSG_DISABLED,
                        "sent": 0, "failed": 0,
                        "pending": outbox.get_status(conn)["pending"],
                        "dead": outbox.get_status(conn)["dead"]}
            due = outbox.fetch_due(conn, limit=batch_size)
            status = outbox.get_status(conn)
            if not due:
                return {"success": True, "status": "ok",
                        "message": "Nothing to sync",
                        "sent": 0, "failed": 0,
                        "pending": status["pending"], "dead": status["dead"]}
            if self.online_client is None:
                return {"success": False, "status": "connection_pending",
                        "message": _MSG_PENDING,
                        "sent": 0, "failed": 0,
                        "pending": status["pending"], "dead": status["dead"]}
            result = self.online_client.post_batch(BATCH_ENDPOINT, due)
            sent_keys = set(result.get("sent") or [])
            failed_map = {f.get("key"): f.get("error", "Unknown error")
                          for f in (result.get("failed") or [])}
            sent_bytes = 0
            for row in due:
                key = row["idempotency_key"]
                if key in sent_keys:
                    outbox.mark_sent(conn, key)
                    sent_bytes += len((row.get("payload_json") or "")
                                      .encode("utf-8"))
                elif key in failed_map:
                    outbox.mark_failed(conn, key, failed_map[key])
                else:
                    outbox.mark_failed(conn, key, "No result from online API")
            self._record_stats(conn, len(sent_keys), sent_bytes)
            after = outbox.get_status(conn)
            failed_count = len(failed_map)
            if failed_count and not sent_keys:
                message = result.get("message") or "Online sync failed"
                return {"success": False,
                        "status": result.get("status", "error"),
                        "message": message, "sent": 0,
                        "failed": failed_count,
                        "pending": after["pending"], "dead": after["dead"]}
            return {"success": failed_count == 0,
                    "status": result.get("status", "ok"),
                    "message": result.get("message") or "Sync complete",
                    "sent": len(sent_keys), "failed": failed_count,
                    "pending": after["pending"], "dead": after["dead"]}
        except Exception as exc:  # sync must never raise into a caller
            logger.warning("Sync run failed (local data kept): %s", exc)
            try:
                pending = outbox.get_status(conn)["pending"]
                dead = outbox.get_status(conn)["dead"]
            except Exception:
                pending, dead = 0, 0
            return {"success": False, "status": "error",
                    "message": "Sync failed: %s" % exc,
                    "sent": 0, "failed": 0,
                    "pending": pending, "dead": dead}

    def trigger_sync(self):
        """Alias for ``sync_data()`` (kept for older callers)."""
        return self.sync_data()

    # -- enqueue (never sends synchronously) -------------------------------
    def sync_to_cloud(self, entity_type, payload, sync_id=None):
        """Queue one change for sync; does NOT send it synchronously."""
        entity_id = None
        if isinstance(payload, dict):
            entity_id = (payload.get("sale_id") or payload.get("id")
                         or payload.get("invoice_no"))
        return self._enqueue(entity_type, entity_id, payload or {},
                             sync_id=sync_id)

    def sync_sale_inventory(self, items, sync_id=None):
        return self._enqueue("sale_inventory", sync_id or "inventory",
                             {"items": list(items or [])}, sync_id=sync_id)

    def sync_sale_loyalty(self, customer_id, total_amount, sync_id=None):
        return self._enqueue("loyalty", customer_id,
                             {"customer_id": customer_id,
                              "total_amount": total_amount}, sync_id=sync_id)

    def sync_customer_purchase_history(self, customer_id, sale_id, sync_id=None):
        return self._enqueue(
            "purchase_history", "%s:%s" % (customer_id, sale_id),
            {"customer_id": customer_id, "sale_id": sale_id}, sync_id=sync_id)

    def sync_sale_report(self, report_data, sync_id=None):
        return self._enqueue("sale_report", sync_id or "report",
                             dict(report_data or {}), sync_id=sync_id)

    def sync_payment_transaction(self, payment_data, sync_id=None):
        data = dict(payment_data or {})
        entity_id = (data.get("transaction_id") or data.get("sale_id")
                     or sync_id or "payment")
        return self._enqueue("payment", entity_id, data, sync_id=sync_id)

    def sync_low_stock_alert(self, product_id, sync_id=None):
        return self._enqueue("low_stock", product_id,
                             {"product_id": product_id}, sync_id=sync_id)

    def sync_backup_trigger(self, backup_type, sync_id=None):
        return self._enqueue("backup", backup_type,
                             {"backup_type": backup_type}, sync_id=sync_id)

    def _enqueue(self, entity_type, entity_id, payload, sync_id=None):
        try:
            conn = self._connect()
            if kill_switch.is_kill_switch_on(conn):
                return {"success": False, "status": "sync_disabled",
                        "message": _MSG_DISABLED}
            key = None
            if sync_id is not None:
                key = "%s:%s:%s" % (entity_type, sync_id, entity_id)
            row = outbox.enqueue(conn, entity_type, entity_id, payload,
                                 idempotency_key=key)
            return {"success": True, "status": "queued",
                    "message": "Queued for sync",
                    "idempotency_key": row["idempotency_key"],
                    "outbox_id": row["id"]}
        except Exception as exc:  # enqueue must never break a sale
            logger.warning("Sync enqueue failed (%s kept locally): %s",
                           entity_type, exc)
            return {"success": False, "status": "error",
                    "message": "Could not queue for sync: %s" % exc}

    # -- status / stats ----------------------------------------------------
    def get_sync_status(self):
        """Outbox counts, kill switch, last error, and volume/cost stats."""
        try:
            conn = self._connect()
            status = outbox.get_status(conn)
            status["success"] = True
            status["status"] = ("sync_disabled"
                                if kill_switch.is_kill_switch_on(conn)
                                else "ok")
            status["kill_switch"] = kill_switch.is_kill_switch_on(conn)
            status["online_configured"] = self.online_client is not None
            status["stats"] = {
                "total_sent": int(outbox.get_control(conn, _STAT_SENT, "0") or 0),
                "total_bytes_approx": int(
                    outbox.get_control(conn, _STAT_BYTES, "0") or 0),
                "last_sync_at": outbox.get_control(conn, _STAT_LAST),
            }
            return status
        except Exception as exc:
            return {"success": False, "status": "error",
                    "message": "Cannot read sync status: %s" % exc,
                    "counts": {"pending": 0, "sent": 0, "failed": 0, "dead": 0},
                    "pending": 0, "sent": 0, "failed": 0, "dead": 0,
                    "oldest_pending": None, "last_error": None,
                    "kill_switch": False, "online_configured": False,
                    "stats": {"total_sent": 0, "total_bytes_approx": 0,
                              "last_sync_at": None}}

    def _record_stats(self, conn, sent_count, sent_bytes):
        now = outbox.utcnow_iso()
        total_sent = int(outbox.get_control(conn, _STAT_SENT, "0") or 0)
        total_bytes = int(outbox.get_control(conn, _STAT_BYTES, "0") or 0)
        outbox.set_control(conn, _STAT_SENT, total_sent + sent_count)
        outbox.set_control(conn, _STAT_BYTES, total_bytes + sent_bytes)
        outbox.set_control(conn, _STAT_LAST, now)


_sync_engine = None


def get_sync_engine():
    """Process-wide singleton (lazy: opens no database on import)."""
    global _sync_engine
    if _sync_engine is None:
        _sync_engine = DataSyncEngine()
    return _sync_engine


__all__ = ["DataSyncEngine", "get_sync_engine", "OnlineClient"]
