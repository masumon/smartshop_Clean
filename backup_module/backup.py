"""SmartShop POS - Backup System (Step 6, real implementation).

What this does, honestly:
  * Daily/automatic AND manual backup of the local SQLite database.
  * Copies use SQLite's online backup API (see backup_module.integrity),
    NOT a raw file copy -- so a backup taken while the POS is running and
    the database is in WAL mode is a consistent snapshot, not a torn file.
  * Every backup file is verified (header + ``PRAGMA integrity_check``)
    before it is kept. A failed verification deletes the bad file and is
    logged as failure -- never as success.
  * Retention: backups older than ``BACKUP_RETENTION_DAYS`` (default 30)
    are pruned, and at most ``BACKUP_RETENTION_COUNT`` (default 30) backup
    files are kept, so the disk cannot fill up silently.
  * ``get_status()`` reports the real last backup time and the real last
    failure reason. When nothing has ever been backed up it says so
    (``never_backed_up``) instead of inventing a time.

Backup files live in ``settings.DATABASE_BACKUP_DIR`` (``database/backups``
by default) as ``backup_YYYYMMDD_HHMMSS_ffffff.db``. Safety copies made
before a restore are ``pre_restore_YYYYMMDD_HHMMSS_ffffff.db``.
"""
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

import settings
from backup_module.integrity import copy_database, verify_backup
from utils import get_current_datetime

logger = logging.getLogger(__name__)

BACKUP_PREFIX = "backup_"
SAFETY_PREFIX = "pre_restore_"


def _now_stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")


def _parse_log_time(value):
    """Parse a backup_logs created_at value; None when unparseable."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(str(value), fmt)
        except (ValueError, TypeError):
            continue
    return None


class BackupManager:
    def __init__(self, db_path=None, backup_dir=None, retention_days=None,
                 retention_count=None, db_manager=None):
        self.db_path = Path(db_path) if db_path else Path(settings.DATABASE_PATH)
        self.backup_dir = (Path(backup_dir) if backup_dir
                           else Path(settings.DATABASE_BACKUP_DIR))
        self.retention_days = (int(retention_days) if retention_days is not None
                               else int(settings.BACKUP_RETENTION_DAYS))
        self.retention_count = (int(retention_count) if retention_count is not None
                                else int(getattr(settings, 'BACKUP_RETENTION_COUNT', 30)))
        self._db_manager = db_manager

    # -- internals ---------------------------------------------------------
    def _get_db(self):
        if self._db_manager is not None:
            return self._db_manager
        from db import get_db
        return get_db()

    def _log(self, backup_file, backup_size, status, backup_type, error_message):
        """Write one backup_logs row. A logging failure must not turn a
        real backup into a reported failure, nor hide a real failure: log
        errors are themselves logged and swallowed."""
        try:
            db = self._get_db()
            try:
                db.execute(
                    "INSERT INTO backup_logs (backup_file, backup_size, status,"
                    " backup_type, error_message, created_at)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (str(backup_file), int(backup_size), status, backup_type,
                     error_message or None, get_current_datetime()))
            except Exception:
                # Legacy database file without the Step 6 columns: fall
                # back to the original 4-column insert.
                db.execute(
                    "INSERT INTO backup_logs (backup_file, backup_size, status,"
                    " created_at) VALUES (?, ?, ?, ?)",
                    (str(backup_file), int(backup_size), status,
                     get_current_datetime()))
        except Exception as e:
            logger.error("Could not write backup log (%s): %s", status, e)

    # -- backup ------------------------------------------------------------
    def create_backup(self, kind='manual'):
        """Create one verified backup. ``kind`` is 'manual', 'auto' or
        'daily' and is stored in backup_logs.backup_type.

        Returns ``{'success': bool, 'backup_file': str, 'backup_size': int,
        'verified': bool, 'pruned': [...]}`` on success, or
        ``{'success': False, 'message': str}`` on failure. A failure is
        also written to backup_logs with status 'failed' and the reason,
        so get_status() can report it honestly.
        """
        kind = kind or 'manual'
        if not self.db_path.exists():
            message = (f"ডাটাবেস ফাইল পাওয়া যায়নি / database file not found: "
                       f"{self.db_path}")
            self._log(self.db_path, 0, 'failed', kind, message)
            return {'success': False, 'message': message}
        try:
            self.backup_dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            message = (f"ব্যাকআপ ফোল্ডার তৈরি যায়নি / cannot create backup"
                       f" directory {self.backup_dir}: {e}")
            self._log(self.db_path, 0, 'failed', kind, message)
            return {'success': False, 'message': message}

        stamp = _now_stamp()
        final_file = self.backup_dir / f"{BACKUP_PREFIX}{stamp}.db"
        tmp_file = self.backup_dir / f"{BACKUP_PREFIX}{stamp}.tmp"
        try:
            copy_database(self.db_path, tmp_file)
        except (sqlite3.Error, OSError) as e:
            message = f"ব্যাকআপ কপি ব্যর্থ / backup copy failed: {e}"
            self._log(final_file, 0, 'failed', kind, message)
            try:
                tmp_file.unlink(missing_ok=True)
            except OSError:
                pass
            return {'success': False, 'message': message}

        check = verify_backup(tmp_file)
        if not check['valid']:
            message = (f"ব্যাকআপ যাচাই ব্যর্থ / backup verification failed: "
                       f"{check['reason']}")
            self._log(final_file, check['size_bytes'], 'failed', kind, message)
            try:
                tmp_file.unlink(missing_ok=True)
            except OSError:
                pass
            return {'success': False, 'message': message}

        try:
            tmp_file.rename(final_file)
        except OSError as e:
            message = f"ব্যাকআপ ফাইল রাখা যায়নি / cannot keep backup file: {e}"
            self._log(final_file, check['size_bytes'], 'failed', kind, message)
            try:
                tmp_file.unlink(missing_ok=True)
            except OSError:
                pass
            return {'success': False, 'message': message}

        self._log(final_file, check['size_bytes'], 'success', kind, None)
        pruned = self.prune_old_backups()
        logger.info("Backup created: %s (%d bytes)", final_file,
                    check['size_bytes'])
        return {'success': True, 'backup_file': str(final_file),
                'backup_size': check['size_bytes'], 'verified': True,
                'pruned': pruned.get('pruned', [])}

    # -- listing / retention -----------------------------------------------
    def list_backups(self, verify=False):
        """Backup + safety-copy files actually on disk, newest first.

        Each entry: ``{'name', 'path', 'size_bytes', 'created_at',
        'type': 'backup' | 'safety', 'verified': bool | None}``.
        ``verify=True`` runs the integrity check on each file (slower,
        use for the backup screen); otherwise ``verified`` is None
        (unchecked, not "ok").
        """
        if not self.backup_dir.exists():
            return []
        entries = []
        for path in sorted(self.backup_dir.glob("*.db"),
                           key=lambda p: p.stat().st_mtime, reverse=True):
            if path.name.startswith(BACKUP_PREFIX):
                kind = 'backup'
            elif path.name.startswith(SAFETY_PREFIX):
                kind = 'safety'
            else:
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            verified = verify_backup(path)['valid'] if verify else None
            entries.append({
                'name': path.name,
                'path': str(path),
                'size_bytes': stat.st_size,
                'created_at': datetime.fromtimestamp(
                    stat.st_mtime).strftime(settings.DATETIME_FORMAT),
                'type': kind,
                'verified': verified,
            })
        return entries

    def get_backup_list(self):
        """Backup history from backup_logs, latest attempt first.

        Ordered by id (insertion order), not just created_at: several
        attempts can share one created_at second, and the latest attempt
        must be identifiable for honest status reporting."""
        try:
            return self._get_db().fetch_all(
                "SELECT * FROM backup_logs ORDER BY id DESC")
        except Exception as e:
            logger.error("Could not read backup logs: %s", e)
            return []

    def prune_old_backups(self):
        """Delete backup files older than retention_days, and keep at most
        retention_count backup files (oldest beyond the count go first).
        The newest safety copy is always kept. Returns
        ``{'pruned': [names], 'kept': int}``; never raises."""
        pruned = []
        try:
            if not self.backup_dir.exists():
                return {'pruned': [], 'kept': 0}
            now = datetime.now()
            backups = []
            safeties = []
            for path in self.backup_dir.glob("*.db"):
                if path.name.startswith(BACKUP_PREFIX):
                    backups.append(path)
                elif path.name.startswith(SAFETY_PREFIX):
                    safeties.append(path)
            backups.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            safeties.sort(key=lambda p: p.stat().st_mtime, reverse=True)

            def _age_days(path):
                try:
                    mtime = datetime.fromtimestamp(path.stat().st_mtime)
                except OSError:
                    return 0
                return (now - mtime).days

            keep_backups = []
            for path in backups:
                if _age_days(path) > self.retention_days:
                    self._delete_file(path, pruned)
                else:
                    keep_backups.append(path)
            for path in keep_backups[self.retention_count:]:
                self._delete_file(path, pruned)
            # Safety copies: prune by age, but always keep the newest one.
            for path in safeties[1:]:
                if _age_days(path) > self.retention_days:
                    self._delete_file(path, pruned)
            kept = len(list(self.backup_dir.glob("*.db")))
            return {'pruned': pruned, 'kept': kept}
        except Exception as e:
            logger.error("Backup pruning failed: %s", e)
            return {'pruned': pruned, 'kept': 0}

    @staticmethod
    def _delete_file(path, pruned):
        try:
            path.unlink()
            pruned.append(path.name)
            logger.info("Pruned old backup: %s", path)
        except OSError as e:
            logger.error("Could not prune backup %s: %s", path, e)

    # -- honest status ------------------------------------------------------
    def get_status(self):
        """Honest backup status -- never invents a success.

        ``status`` is one of: 'ok' (a successful backup exists and it is
        the latest attempt), 'never_backed_up' (no backup and no attempt
        on record), 'last_failed' (the latest attempt failed -- see
        ``last_failure_reason``), 'disabled' (automatic backup switched
        off in settings; last backup info is still reported).
        """
        # A status query must never create the database: when the live DB
        # file does not exist yet, there are no log rows to read.
        logs = self.get_backup_list() if self.db_path.exists() else []
        last_success = None
        last_failure = None
        latest_attempt_failed = None
        for row in logs:
            parsed = _parse_log_time(row.get('created_at'))
            if latest_attempt_failed is None:
                # Logs are newest-first: the first row is the latest attempt.
                latest_attempt_failed = (row.get('status') == 'failed')
            if row.get('status') == 'success' and last_success is None:
                last_success = {'at': parsed, 'file': row.get('backup_file'),
                                'size_bytes': row.get('backup_size')}
            if row.get('status') == 'failed' and last_failure is None:
                last_failure = {'at': parsed,
                                'reason': row.get('error_message')
                                or row.get('message') or 'অজানা কারণ / unknown reason'}
        on_disk = self.list_backups()
        disk_backups = [b for b in on_disk if b['type'] == 'backup']
        total_size = sum(b['size_bytes'] for b in on_disk)
        enabled = bool(getattr(settings, 'BACKUP_ENABLED', True))
        if last_success is None and disk_backups:
            # Logs were lost/restored but a real file exists: report the
            # file, not a made-up log time.
            newest = disk_backups[0]
            last_success = {'at': _parse_log_time(newest['created_at']),
                            'file': newest['path'],
                            'size_bytes': newest['size_bytes']}
        if latest_attempt_failed:
            status = 'last_failed'
        elif last_success is None:
            status = 'never_backed_up'
        elif not enabled:
            status = 'disabled'
        else:
            status = 'ok'
        return {
            'status': status,
            'enabled': enabled,
            'backup_dir': str(self.backup_dir),
            'database_path': str(self.db_path),
            'retention_days': self.retention_days,
            'retention_count': self.retention_count,
            'backup_count': len(disk_backups),
            'total_size_bytes': total_size,
            'last_backup_at': (last_success['at'].strftime(settings.DATETIME_FORMAT)
                               if last_success and last_success['at'] else None),
            'last_backup_file': last_success['file'] if last_success else None,
            'last_backup_size_bytes': (last_success['size_bytes']
                                       if last_success else None),
            'last_failure_at': (last_failure['at'].strftime(settings.DATETIME_FORMAT)
                                if last_failure and last_failure['at'] else None),
            'last_failure_reason': last_failure['reason'] if last_failure else None,
        }

    # -- restore (delegates to backup_module.restore) ------------------------
    def restore_backup(self, backup_file):
        """Restore the live DB from ``backup_file`` (see restore.py:
        integrity-checked first, current DB safety-copied first)."""
        from backup_module.restore import restore_backup as _restore
        return _restore(backup_file, db_path=self.db_path,
                        backup_dir=self.backup_dir)


_backup_manager = None


def get_backup_manager():
    """ব্যাকআপ ম্যানেজার পান"""
    global _backup_manager
    if _backup_manager is None:
        _backup_manager = BackupManager()
    return _backup_manager
