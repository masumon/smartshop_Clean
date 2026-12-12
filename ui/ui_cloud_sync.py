"""ক্লাউড সিঙ্ক ম্যানেজমেন্ট উইন্ডো (Step 8: real status).

The window shows REAL sync state, never a hardcoded claim:

* counts come from the local outbox — the Step 8 ``sync_outbox``
  table (worker C) plus the legacy ``cloud_sync_queue`` table, summed
  — pending / sent / failed / dead; the last error from the newest
  failed row (``sync_outbox.last_error`` first), the last sync time
  and bytes sent from the sent rows and the engine's volume stats;
* the sync engine (``cloud_sync.sync_engine``) is imported
  defensively — worker C is rewriting it in parallel, so every engine
  call goes through ``getattr`` fallbacks and the window keeps working
  (showing 'সংযোগ বাকি') when the engine is absent or mid-change.
  When the engine offers ``get_sync_status`` (it does since worker C's
  Step 8 landing) its values are merged over the table-derived ones;
* the kill-switch is the SAME persisted local flag the engine reads:
  ``sync_control`` table, key ``sync_kill_switch`` (see
  ``cloud_sync.kill_switch``), plus the ``SYNC_KILL_SWITCH=1`` env
  override for reads. Toggling requires the ``manage_settings``
  permission when a ``user_id`` is known (owner/admin); without a
  user context the toggle is shown as the task specifies.

All logic lives in the pure functions below (``get_sync_status_view``,
``get_kill_switch`` / ``set_kill_switch`` / ``toggle_kill_switch``,
``retry_sync_now``, ``get_sync_indicator_text``) so it is testable
without opening a window; the Tk class only renders those values.
"""
import json
import logging
import os
import tkinter as tk
from tkinter import ttk, messagebox

logger = logging.getLogger(__name__)

# Outbox statuses, grouped into the four buckets the UI shows. Unknown
# statuses are reported under 'other' instead of being silently dropped.
_SENT_STATUSES = ("sent", "synced", "done", "success")
_FAILED_STATUSES = ("failed", "error")
_DEAD_STATUSES = ("dead", "dead_letter")
_PENDING_STATUSES = ("pending", "queued", "retrying")

# The control table DDL matches cloud_sync.outbox exactly (same columns,
# same shape) so whichever module creates it first, the other still
# works — never add columns here without updating outbox.py too.
_CONTROL_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS sync_control (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL DEFAULT ''
    )
"""
# Same key the engine reads (cloud_sync.kill_switch.CONTROL_KEY).
_KILL_SWITCH_KEY = "sync_kill_switch"
_KILL_SWITCH_ENV_VAR = "SYNC_KILL_SWITCH"


# -- DB resolution ---------------------------------------------------------
def _resolve_db(db=None, db_path=None):
    """Return a DatabaseManager: the given one, one for ``db_path``, or
    the app default. Returns None (never raises) when unavailable."""
    if db is not None:
        return db
    try:
        if db_path is not None:
            from db import DatabaseManager
            return DatabaseManager(db_path=db_path)
        from db import get_db
        return get_db()
    except Exception as exc:
        logger.warning("Sync status: DB unavailable: %s", exc)
        return None


def _ensure_control_table(db):
    db.execute(_CONTROL_TABLE_SQL)


# -- engine (defensive: worker C is rewriting it) --------------------------
def _load_engine():
    """The sync engine, or None when it cannot be imported/created."""
    try:
        from cloud_sync.sync_engine import get_sync_engine
        return get_sync_engine()
    except Exception as exc:
        logger.debug("Sync engine unavailable: %s", exc)
        return None


def _engine_status_dict(engine):
    """Engine-reported status merged in when the engine offers it.

    Current engine has no ``get_sync_status``; worker C may add it.
    Any shape is tolerated: only known keys are picked up, everything
    else is ignored, and a broken engine call never raises here.
    """
    if engine is None:
        return {}
    getter = getattr(engine, "get_sync_status", None)
    if not callable(getter):
        return {}
    try:
        status = getter()
    except Exception as exc:
        logger.warning("Sync engine get_sync_status failed: %s", exc)
        return {}
    if not isinstance(status, dict):
        return {}
    merged = {}
    for key in ("status", "pending", "sent", "failed", "dead",
                "last_error", "last_sync_at", "bytes_sent",
                "kill_switch", "enabled"):
        if key in status:
            merged[key] = status[key]
    # Volume stats arrive nested: stats.last_sync_at / total_bytes_approx.
    # Only truthy values override the table-derived ones (a zero total
    # must not wipe out bytes already counted from the sent rows).
    stats = status.get("stats")
    if isinstance(stats, dict):
        if stats.get("last_sync_at"):
            merged["last_sync_at"] = stats["last_sync_at"]
        if stats.get("total_bytes_approx"):
            merged["bytes_sent"] = stats["total_bytes_approx"]
    return merged


# -- kill-switch -----------------------------------------------------------
def get_kill_switch(db=None, db_path=None):
    """True when sync is stopped by the kill-switch (default False).

    The ``SYNC_KILL_SWITCH=1`` env override (see
    ``cloud_sync.kill_switch``) counts as on even with no DB flag.
    """
    if os.environ.get(_KILL_SWITCH_ENV_VAR, "").strip() == "1":
        return True
    db = _resolve_db(db, db_path)
    if db is None:
        return False
    try:
        _ensure_control_table(db)
        row = db.fetch_one(
            "SELECT value FROM sync_control WHERE key = ?",
            (_KILL_SWITCH_KEY,))
        if row:
            return str(row["value"]).strip() in ("1", "true", "on", "yes")
    except Exception as exc:
        logger.warning("Kill-switch read failed: %s", exc)
    return False


def _may_toggle_kill_switch(db, user_id, permission_manager):
    """(allowed, message): owner/admin only when a user is known.

    ``manage_settings`` is the existing permission for this (Admin and
    Manager hold it). When no ``user_id`` is given, or the permission
    system itself is unavailable, the toggle is allowed — the window
    is only reachable from inside the POS — and the reason is noted
    in the log, not hidden.
    """
    if user_id is None:
        return True, ""
    try:
        pm = permission_manager
        if pm is None:
            from auth.permissions import PermissionManager
            pm = PermissionManager(db=db)
        if pm.user_has_permission(user_id, "manage_settings"):
            return True, ""
        return False, "কিল-সুইচ বদলাতে owner/admin অনুমতি লাগবে"
    except Exception as exc:
        logger.warning("Kill-switch permission check unavailable: %s", exc)
        return True, ""


def set_kill_switch(enabled, db=None, db_path=None, user_id=None,
                    permission_manager=None):
    """Persist the kill-switch (True = sync STOPPED) and, best-effort,
    push it to the engine when it exposes ``set_kill_switch``."""
    db = _resolve_db(db, db_path)
    if db is None:
        return {"success": False, "kill_switch": bool(enabled),
                "message": "ডাটাবেস পাওয়া যায়নি"}
    allowed, message = _may_toggle_kill_switch(db, user_id,
                                               permission_manager)
    if not allowed:
        return {"success": False, "kill_switch": get_kill_switch(db=db),
                "message": message}
    try:
        _ensure_control_table(db)
        db.execute(
            "INSERT INTO sync_control (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (_KILL_SWITCH_KEY, "1" if enabled else "0"))
    except Exception as exc:
        logger.error("Kill-switch write failed: %s", exc)
        return {"success": False, "kill_switch": get_kill_switch(db=db),
                "message": f"কিল-সুইচ সংরক্ষণ করা যায়নি: {exc}"}
    engine = _load_engine()
    setter = getattr(engine, "set_kill_switch", None) if engine else None
    if callable(setter):
        try:
            setter(bool(enabled))
        except Exception as exc:  # local flag already saved; engine sync
            logger.warning("Engine kill-switch push failed: %s", exc)
    return {"success": True, "kill_switch": bool(enabled),
            "message": "সিঙ্ক বন্ধ করা হয়েছে" if enabled
            else "সিঙ্ক চালু করা হয়েছে"}


def toggle_kill_switch(db=None, db_path=None, user_id=None,
                       permission_manager=None):
    """Flip the kill-switch and return the new state."""
    current = get_kill_switch(db=db, db_path=db_path)
    return set_kill_switch(not current, db=db, db_path=db_path,
                           user_id=user_id,
                           permission_manager=permission_manager)


# -- status view -----------------------------------------------------------
def _count_one_table(db, table, payload_col):
    """(counts, last_error, last_sync_at, bytes_sent) from one outbox
    table. All zeros/None when the table is missing or empty."""
    counts = {"pending": 0, "sent": 0, "failed": 0, "dead": 0, "other": 0}
    last_error = None
    last_sync_at = None
    bytes_sent = 0
    try:
        exists = db.fetch_one(
            "SELECT 1 AS ok FROM sqlite_master WHERE type = 'table'"
            " AND name = ?", (table,))
        if not exists:
            # Table not created yet (e.g. engine never ran): genuinely
            # empty, not an error — return zeros quietly instead of
            # logging a "no such table" error on every status read.
            return counts, last_error, last_sync_at, bytes_sent
        rows = db.fetch_all(
            f"SELECT status, COUNT(*) AS n FROM {table} GROUP BY status")
    except Exception as exc:
        logger.debug("%s unreadable: %s", table, exc)
        return counts, last_error, last_sync_at, bytes_sent
    for row in rows or []:
        status = str(row.get("status") or "").strip().lower()
        n = int(row.get("n") or 0)
        if status in _PENDING_STATUSES:
            counts["pending"] += n
        elif status in _SENT_STATUSES:
            counts["sent"] += n
        elif status in _FAILED_STATUSES:
            counts["failed"] += n
        elif status in _DEAD_STATUSES:
            counts["dead"] += n
        else:
            counts["other"] += n
    # Last sync time + bytes sent: the sent rows only.
    try:
        row = db.fetch_one(
            f"SELECT MAX(created_at) AS last_sync_at,"
            f" COALESCE(SUM(LENGTH({payload_col})), 0) AS bytes_sent"
            f" FROM {table} WHERE status IN"
            " ('sent', 'synced', 'done', 'success')")
        if row:
            last_sync_at = row.get("last_sync_at")
            bytes_sent = int(row.get("bytes_sent") or 0)
    except Exception as exc:
        logger.debug("Sent-rows summary failed for %s: %s", table, exc)
    # Last error: a dedicated last_error column when the table has one
    # (sync_outbox), else the newest failed row's payload ('error' /
    # 'message' key).
    try:
        columns = db.fetch_all(f"PRAGMA table_info({table})")
        colnames = {str(c.get("name")) for c in (columns or [])}
        error_col = next(
            (c for c in ("last_error", "error_message", "error")
             if c in colnames), None)
        if error_col:
            row = db.fetch_one(
                f"SELECT {error_col} AS err FROM {table}"
                " WHERE status IN ('failed', 'error', 'dead')"
                f" AND {error_col} IS NOT NULL AND {error_col} != ''"
                " ORDER BY updated_at DESC, id DESC LIMIT 1")
            if row and row.get("err"):
                last_error = str(row["err"])
        else:
            row = db.fetch_one(
                f"SELECT {payload_col} AS payload FROM {table}"
                " WHERE status IN ('failed', 'error', 'dead')"
                " ORDER BY created_at DESC, id DESC LIMIT 1")
            if row and row.get("payload"):
                try:
                    payload = json.loads(row["payload"])
                    if isinstance(payload, dict):
                        last_error = (payload.get("error")
                                      or payload.get("message"))
                except (ValueError, TypeError):
                    pass
    except Exception as exc:
        logger.debug("Last-error lookup failed for %s: %s", table, exc)
    return counts, last_error, last_sync_at, bytes_sent


def _queue_counts(db):
    """(total_counts, legacy_counts, last_error, last_sync_at,
    bytes_sent) from the local outboxes.

    ``total_counts`` sums the Step 8 ``sync_outbox`` and the legacy
    ``cloud_sync_queue`` rows, so nothing is hidden when a DB still
    carries the older table. ``legacy_counts`` is the
    ``cloud_sync_queue`` part alone — the engine's counts cover
    ``sync_outbox`` only, so the view adds the legacy part back on top
    of an engine merge instead of letting the engine hide it.
    All zeros/None when both tables are missing or empty."""
    outbox, err_outbox, sync_outbox, bytes_outbox = _count_one_table(
        db, "sync_outbox", "payload_json")
    legacy, err_legacy, sync_legacy, bytes_legacy = _count_one_table(
        db, "cloud_sync_queue", "data_json")
    total = {key: outbox[key] + legacy[key] for key in outbox}
    last_error = err_outbox if err_outbox is not None else err_legacy
    if sync_outbox and sync_legacy:
        last_sync_at = max(sync_outbox, sync_legacy)
    else:
        last_sync_at = sync_outbox or sync_legacy
    return (total, legacy, last_error, last_sync_at,
            bytes_outbox + bytes_legacy)


def get_sync_status_view(db=None, db_path=None, engine=None):
    """Real sync status as a plain dict (no Tk needed).

    Keys: ``status`` ('connection_pending' until the engine reports
    otherwise), ``pending`` / ``sent`` / ``failed`` / ``dead`` /
    ``other`` (outbox counts), ``last_error``, ``last_sync_at``,
    ``bytes_sent``, ``kill_switch`` (bool), ``engine_available``
    (bool). Engine values, when the engine offers ``get_sync_status``,
    override the outbox-derived ones for the keys it provides —
    except the four counts, where the engine covers ``sync_outbox``
    only and the legacy ``cloud_sync_queue`` rows are added on top.
    """
    db = _resolve_db(db, db_path)
    if engine is None:
        engine = _load_engine()
    engine_available = engine is not None
    if db is not None:
        counts, legacy_counts, last_error, last_sync_at, bytes_sent = \
            _queue_counts(db)
    else:
        counts = {"pending": 0, "sent": 0, "failed": 0, "dead": 0,
                  "other": 0}
        legacy_counts = dict(counts)
        last_error, last_sync_at, bytes_sent = None, None, 0
    view = {
        "status": "connection_pending",
        "pending": counts["pending"],
        "sent": counts["sent"],
        "failed": counts["failed"],
        "dead": counts["dead"],
        "other": counts["other"],
        "last_error": last_error,
        "last_sync_at": last_sync_at,
        "bytes_sent": bytes_sent,
        "kill_switch": get_kill_switch(db=db) if db is not None else False,
        "engine_available": engine_available,
    }
    merged = _engine_status_dict(engine)
    for key, value in merged.items():
        if value is None:
            continue
        # Engine counts cover sync_outbox only; the legacy
        # cloud_sync_queue rows are additive on top, so an engine
        # merge never hides them.
        if key in ("pending", "sent", "failed", "dead"):
            view[key] = value + legacy_counts[key]
        else:
            view[key] = value
    if view["status"] == "connection_pending" and engine_available:
        # Engine exists but reports nothing yet: queue state is the
        # honest summary.
        if view["failed"] or view["dead"]:
            view["status"] = "has_failed"
        elif view["pending"]:
            view["status"] = "pending"
        elif view["sent"]:
            view["status"] = "ok"
    return view


def get_sync_indicator_text(db=None, db_path=None, engine=None):
    """One-line Bangla summary for the dashboard; never raises."""
    try:
        view = get_sync_status_view(db=db, db_path=db_path, engine=engine)
    except Exception:
        return "☁️ সিঙ্ক: —"
    if view["kill_switch"]:
        state = "বন্ধ (কিল-সুইচ)"
    elif not view["engine_available"]:
        state = "সংযোগ বাকি"
    elif view["failed"] or view["dead"]:
        state = f"ত্রুটি: {view['failed'] + view['dead']}টি ব্যর্থ"
    elif view["pending"]:
        state = f"{view['pending']}টি বাকি"
    else:
        state = "সিঙ্ক হয়েছে"
    last = view["last_sync_at"] or "—"
    return (f"☁️ সিঙ্ক: {state} • বাকি {view['pending']} • "
            f"পাঠানো {view['sent']} • শেষ {last}")


def retry_sync_now(db=None, db_path=None, engine=None, user_id=None):
    """Retry sync now: calls the engine's ``trigger_sync`` when one is
    available. Refuses (without touching the queue) while the
    kill-switch is on; reports 'সংযোগ বাকি' when there is no engine."""
    db = _resolve_db(db, db_path)
    if db is not None and get_kill_switch(db=db):
        return {"success": False, "status": "killed",
                "message": "কিল-সুইচ চালু আছে — সিঙ্ক বন্ধ; আগে কিল-সুইচ বন্ধ করুন"}
    if engine is None:
        engine = _load_engine()
    trigger = getattr(engine, "trigger_sync", None) if engine else None
    if not callable(trigger):
        return {"success": False, "status": "connection_pending",
                "message": "সংযোগ বাকি / Connection pending: ক্লাউড সিঙ্ক এখনো যুক্ত হয়নি"}
    try:
        result = trigger()
    except Exception as exc:
        logger.error("Retry sync failed: %s", exc)
        return {"success": False, "status": "error",
                "message": f"সিঙ্ক চেষ্টা ব্যর্থ: {exc}"}
    if isinstance(result, dict):
        result.setdefault("status", "ok")
        return result
    return {"success": True, "status": "ok",
            "message": "সিঙ্ক চেষ্টা করা হয়েছে"}


# -- Tk window (renders the pure functions above) ---------------------------
class CloudSyncWindow:
    """ক্লাউড সিঙ্ক কনফিগারেশন এবং পরিচালনা উইন্ডো"""

    def __init__(self, parent, user_id=None, db=None, engine=None):
        self.window = tk.Toplevel(parent)
        self.window.title("☁️ ক্লাউড সিঙ্ক")
        self.window.geometry("700x620")
        self.window.transient(parent)
        self.user_id = user_id
        self._db = db
        # Injectable for tests; None means "load the real engine lazily"
        # (production behaviour).
        self._engine = engine
        self._vars = {}
        self.setup_ui()
        self.refresh_status()

    def _status_var(self, key, initial="—"):
        var = tk.StringVar(value=initial)
        self._vars[key] = var
        return var

    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="☁️ ক্লাউড সিঙ্ক সেটিংস",
                  font=('Arial', 14, 'bold')).pack(pady=(0, 10))

        # Live status (real values from get_sync_status_view)
        status_frame = ttk.LabelFrame(main_frame, text="সংযোগ অবস্থা",
                                      padding=10)
        status_frame.pack(fill=tk.X, pady=10)
        for key, label in (
                ("status_line", "☁️ অবস্থা:"),
                ("counts_line", "📊 সারি:"),
                ("last_sync_line", "🕒 শেষ সিঙ্ক:"),
                ("bytes_line", "📦 পাঠানো ডেটা:"),
                ("error_line", "⚠️ শেষ ত্রুটি:"),
                ("kill_line", "🛑 কিল-সুইচ:")):
            row = ttk.Frame(status_frame)
            row.pack(fill=tk.X, pady=2)
            ttk.Label(row, text=label, font=('Arial', 11, 'bold'),
                      width=16).pack(side=tk.LEFT)
            ttk.Label(row, textvariable=self._status_var(key),
                      font=('Arial', 11)).pack(side=tk.LEFT)

        # Kill-switch + retry controls
        ctl_frame = ttk.LabelFrame(main_frame, text="নিয়ন্ত্রণ", padding=10)
        ctl_frame.pack(fill=tk.X, pady=10)
        ttk.Button(ctl_frame, text="🛑 কিল-সুইচ বদলান",
                   command=self.on_toggle_kill_switch).pack(
                       side=tk.LEFT, padx=5)
        ttk.Button(ctl_frame, text="🔄 এখনই সিঙ্ক করুন",
                   command=self.on_retry_sync).pack(side=tk.LEFT, padx=5)
        ttk.Button(ctl_frame, text="রিফ্রেশ",
                   command=self.refresh_status).pack(side=tk.LEFT, padx=5)

        # Configuration (kept from the previous screen; saving is still
        # pending until the cloud connection step lands).
        config_frame = ttk.LabelFrame(main_frame, text="কনফিগারেশন",
                                      padding=10)
        config_frame.pack(fill=tk.X, pady=10)

        ttk.Label(config_frame, text="এন্ডপয়েন্ট:").pack(anchor=tk.W)
        ttk.Entry(config_frame, width=60).pack(fill=tk.X, pady=5)

        ttk.Label(config_frame, text="এক্সেস কী:").pack(anchor=tk.W)
        ttk.Entry(config_frame, show="*", width=60).pack(fill=tk.X, pady=5)

        ttk.Label(config_frame, text="গোপন কী:").pack(anchor=tk.W)
        ttk.Entry(config_frame, show="*", width=60).pack(fill=tk.X, pady=5)

        # Sync options (kept from the previous screen)
        sync_frame = ttk.LabelFrame(main_frame, text="সিঙ্ক অপশন",
                                    padding=10)
        sync_frame.pack(fill=tk.X, pady=10)

        auto_sync_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(sync_frame, text="স্বয়ংক্রিয় সিঙ্ক সক্ষম করুন",
                        variable=auto_sync_var).pack(anchor=tk.W)

        ttk.Label(sync_frame,
                  text="সিঙ্ক ইন্টারভাল (মিনিট):").pack(anchor=tk.W,
                                                       pady=(10, 5))
        ttk.Spinbox(sync_frame, from_=5, to=60, width=10).pack(anchor=tk.W)

        # Buttons
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=20)

        ttk.Button(btn_frame, text="💾 সংরক্ষণ",
                   command=lambda: messagebox.showwarning(
                       "সংযোগ বাকি",
                       "সেটিংস সংরক্ষণ এখনো চালু হয়নি")).pack(
                           side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বন্ধ করুন",
                   command=self.window.destroy).pack(side=tk.RIGHT, padx=5)

    def refresh_status(self):
        """Reload the live values into the labels; never crashes the
        window when the DB/engine is unavailable."""
        try:
            view = get_sync_status_view(db=self._db, engine=self._engine)
        except Exception as exc:
            logger.warning("Sync status refresh failed: %s", exc)
            view = None
        if view is None:
            self._vars["status_line"].set("পড়া যায়নি")
            return
        status_text = {
            "connection_pending": "সংযোগ বাকি",
            "pending": "বাকি আছে",
            "has_failed": "ব্যর্থ সারি আছে",
            "sync_disabled": "বন্ধ (কিল-সুইচ)",
            "error": "ত্রুটি",
            "ok": "সিঙ্ক হয়েছে",
        }.get(view["status"], str(view["status"]))
        self._vars["status_line"].set(status_text)
        self._vars["counts_line"].set(
            f"বাকি {view['pending']} • পাঠানো {view['sent']} • "
            f"ব্যর্থ {view['failed']} • মৃত {view['dead']}")
        self._vars["last_sync_line"].set(str(view["last_sync_at"] or "—"))
        self._vars["bytes_line"].set(f"{view['bytes_sent']} বাইট")
        self._vars["error_line"].set(str(view["last_error"] or "নেই"))
        self._vars["kill_line"].set(
            "চালু — সিঙ্ক বন্ধ আছে" if view["kill_switch"]
            else "বন্ধ — সিঙ্ক চালু আছে")

    def on_toggle_kill_switch(self):
        result = toggle_kill_switch(db=self._db, user_id=self.user_id)
        if result.get("success"):
            messagebox.showinfo("কিল-সুইচ", result.get("message", ""))
        else:
            messagebox.showerror("ব্যর্থ", result.get("message", ""))
        self.refresh_status()

    def on_retry_sync(self):
        result = retry_sync_now(db=self._db, engine=self._engine)
        if result.get("success"):
            messagebox.showinfo("সিঙ্ক", result.get("message", "সিঙ্ক হয়েছে"))
        else:
            messagebox.showwarning("সিঙ্ক", result.get("message", "সিঙ্ক হয়নি"))
        self.refresh_status()
