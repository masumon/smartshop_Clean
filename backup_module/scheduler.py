"""Backup Scheduler (Step 6, real implementation).

Daily automatic backup without blocking the POS: a daemon thread wakes
every ``check_interval_seconds`` (default 5 minutes), asks the
BackupManager whether a backup is due, and runs one only when due. The
POS main thread is never blocked and the process can exit while the
thread is waiting (daemon thread).

"Due" means: no successful backup on record yet, OR the last success is
older than 24 hours, OR today's scheduled time (``AUTO_BACKUP_TIME``,
default "02:00") has passed and the last success predates it. A missed
day is therefore caught up at the next check instead of being skipped
forever.

``schedule_backup()`` (kept for backward compatibility) now returns the
real scheduler status -- enabled flag, daily time and next run -- instead
of the old "connection pending" stub. Its ``success`` means "the
scheduler is configured and available", NOT that a backup just ran;
whether a backup actually happened is reported by
``BackupManager.get_status()``.

Auto-start (Step 8): ``ensure_auto_backup_started()`` starts the daily
scheduler once per process (module-level flag guards double-start) and
never raises — a missing backup directory is created first. It is
called automatically on ``import backup_module`` when the app runs in
production (ENVIRONMENT=production) or SMARTSHOP_AUTO_BACKUP=1, and
skipped in test/development runs so importing the package in tests
never spawns a thread. ``main()`` may also call it explicitly right
after login for an earlier start; no ``main.py`` change is required
for the import-time path.
"""
import logging
import os
import threading
from datetime import datetime, time, timedelta
from pathlib import Path

import settings

logger = logging.getLogger(__name__)

DEFAULT_CHECK_INTERVAL_SECONDS = int(
    getattr(settings, 'BACKUP_CHECK_INTERVAL_SECONDS', 300))


def parse_daily_time(value):
    """Parse "HH:MM" -> datetime.time; raises ValueError when invalid."""
    hours, minutes = str(value).strip().split(":")
    hours, minutes = int(hours), int(minutes)
    if not 0 <= hours <= 23 or not 0 <= minutes <= 59:
        raise ValueError(f"Invalid daily backup time: {value!r}")
    return time(hour=hours, minute=minutes)


def next_daily_run(now, daily_time="02:00"):
    """Next datetime at/after ``now`` when the daily backup should run."""
    target = parse_daily_time(daily_time)
    candidate = datetime.combine(now.date(), target)
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate


def should_run_now(last_success_at, now=None, daily_time="02:00",
                   interval_hours=24):
    """True when a daily backup is due.

    ``last_success_at`` is a datetime, a "%Y-%m-%d %H:%M:%S" string, or
    None (never backed up -> due). ``now`` defaults to datetime.now().
    """
    now = now or datetime.now()
    if last_success_at is None:
        return True
    if isinstance(last_success_at, str):
        try:
            last_success_at = datetime.strptime(
                last_success_at, settings.DATETIME_FORMAT)
        except ValueError:
            try:
                last_success_at = datetime.fromisoformat(last_success_at)
            except ValueError:
                return True  # Unparseable history: back up, don't skip.
    if now - last_success_at >= timedelta(hours=interval_hours):
        return True
    scheduled_today = datetime.combine(now.date(),
                                       parse_daily_time(daily_time))
    return now >= scheduled_today and last_success_at < scheduled_today


class BackupScheduler:
    """Daemon-thread daily backup scheduler (non-blocking)."""

    def __init__(self, manager=None, daily_time=None,
                 check_interval_seconds=None, enabled=None):
        self.daily_time = daily_time or getattr(
            settings, 'AUTO_BACKUP_TIME', '02:00')
        self.check_interval_seconds = (
            check_interval_seconds if check_interval_seconds is not None
            else DEFAULT_CHECK_INTERVAL_SECONDS)
        self.enabled = (bool(getattr(settings, 'BACKUP_ENABLED', True))
                        if enabled is None else bool(enabled))
        self._manager = manager
        self._thread = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.last_result = None
        self.last_run_at = None

    def _get_manager(self):
        if self._manager is not None:
            return self._manager
        from backup_module.backup import BackupManager
        return BackupManager()

    def run_once_if_due(self, now=None):
        """Run one backup if due. Returns ``{'ran': bool, 'result': dict
        | None, 'reason': str}``; never raises, never claims a backup
        that did not happen."""
        now = now or datetime.now()
        if not self.enabled:
            return {'ran': False, 'result': None,
                    'reason': 'অটো ব্যাকআপ বন্ধ / auto backup disabled'}
        try:
            manager = self._get_manager()
            status = manager.get_status()
            last_success = status.get('last_backup_at')
            if not should_run_now(last_success, now=now,
                                  daily_time=self.daily_time):
                return {'ran': False, 'result': None,
                        'reason': 'এখনো সময় হয়নি / not due yet'}
            result = manager.create_backup(kind='auto')
        except Exception as e:
            logger.error("Scheduled backup failed: %s", e)
            return {'ran': False, 'result': None,
                    'reason': f'ব্যাকআপ ব্যর্থ / backup failed: {e}'}
        with self._lock:
            self.last_result = result
            self.last_run_at = now.strftime(settings.DATETIME_FORMAT)
        if result.get('success'):
            logger.info("Scheduled daily backup done: %s",
                        result.get('backup_file'))
        else:
            logger.error("Scheduled daily backup failed: %s",
                         result.get('message'))
        return {'ran': True, 'result': result,
                'reason': 'ব্যাকআপ হয়েছে / backup ran'
                if result.get('success') else result.get('message', '')}

    def _loop(self):
        while not self._stop.wait(self.check_interval_seconds):
            try:
                self.run_once_if_due()
            except Exception as e:  # keep the thread alive on any error
                logger.error("Backup scheduler loop error: %s", e)

    def start(self):
        """Start the daemon thread. Safe to call twice (second call is a
        no-op returning the same status)."""
        if self._thread is not None and self._thread.is_alive():
            return self.status()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="backup-scheduler",
                                        daemon=True)
        self._thread.start()
        logger.info("Backup scheduler started (daily %s, check every %ss)",
                    self.daily_time, self.check_interval_seconds)
        return self.status()

    def stop(self):
        """Stop the thread (waits briefly); POS shutdown stays fast."""
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=2.0)
        return self.status()

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def status(self):
        """Honest scheduler status (no backup is claimed here)."""
        try:
            manager = self._get_manager()
            backup_status = manager.get_status()
            last_backup_at = backup_status.get('last_backup_at')
        except Exception:
            last_backup_at = None
        now = datetime.now()
        return {
            'success': True,
            'status': 'scheduler_ready' if self.enabled else 'scheduler_disabled',
            'enabled': self.enabled,
            'running': self.running,
            'daily_time': self.daily_time,
            'check_interval_seconds': self.check_interval_seconds,
            'next_backup_at': next_daily_run(now, self.daily_time).strftime(
                settings.DATETIME_FORMAT),
            'last_backup_at': last_backup_at,
            'last_run_at': self.last_run_at,
            'last_result': self.last_result,
        }


_scheduler = None


def get_scheduler():
    """Process-wide scheduler (created on first use, not started)."""
    global _scheduler
    if _scheduler is None:
        _scheduler = BackupScheduler()
    return _scheduler


def start_daily_backup_scheduler():
    """Start the daily backup scheduler in the background (call once at
    POS startup). Returns the scheduler status."""
    return get_scheduler().start()


_auto_start_attempted = False


def ensure_auto_backup_started():
    """Start the daily backup scheduler once per process (Step 8).

    Safe to call repeatedly: after the first attempt the module-level
    flag makes later calls return the current status without starting
    a second thread (``BackupScheduler.start()`` is itself idempotent).
    Never raises: a missing backup directory is created first, and any
    failure is logged and returned as a ``success: False`` status so
    app startup can never break on the scheduler.
    """
    global _auto_start_attempted
    if _auto_start_attempted:
        try:
            return get_scheduler().status()
        except Exception as exc:
            return {"success": False, "status": "scheduler_error",
                    "message": f"scheduler status unavailable: {exc}"}
    _auto_start_attempted = True
    try:
        backup_dir = Path(getattr(settings, "DATABASE_BACKUP_DIR",
                                  "database/backups"))
        backup_dir.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        logger.warning("Could not create backup dir: %s", exc)
    try:
        return start_daily_backup_scheduler()
    except Exception as exc:
        logger.error("Auto-start of backup scheduler failed: %s", exc)
        return {"success": False, "status": "scheduler_error",
                "message": f"ব্যাকআপ সময়সূচি চালু করা যায়নি: {exc}"}


def _maybe_auto_start_on_import():
    """Import-time auto-start (Step 8 wiring).

    Runs only in production (the real POS) or when
    SMARTSHOP_AUTO_BACKUP=1 is set explicitly. Test/development runs
    skip it so importing ``backup_module`` never spawns a thread
    there. Never raises.
    """
    try:
        env = os.environ.get("ENVIRONMENT",
                             getattr(settings, "ENVIRONMENT", "production"))
        explicit = os.environ.get("SMARTSHOP_AUTO_BACKUP", "").lower() \
            in ("1", "true", "yes")
        if env == "production" or explicit:
            ensure_auto_backup_started()
    except Exception as exc:
        logger.warning("Backup scheduler import-time start skipped: %s",
                       exc)


def schedule_backup():
    """Backward-compatible entry point: real scheduler status.

    ``success`` here means the scheduler is configured and available.
    It does NOT mean a backup just ran -- see
    ``BackupManager.get_status()`` for the real last-backup state.
    """
    try:
        return get_scheduler().status()
    except Exception as e:
        return {'success': False, 'status': 'scheduler_error',
                'message': f'ব্যাকআপ সময়সূচি পড়া যায়নি / scheduler unavailable: {e}'}
