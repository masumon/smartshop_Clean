"""Restore Backup (Step 6, real implementation).

Rules, in order -- a restore never destroys data silently:
  1. The backup file is integrity-checked FIRST (header + ``PRAGMA
     integrity_check``). A corrupt/missing backup is refused and the live
     database is not touched at all.
  2. The current database is safety-copied to
     ``pre_restore_YYYYMMDD_HHMMSS_ffffff.db`` in the backup directory and
     that copy is verified. If the safety copy cannot be made or verified,
     the restore is aborted -- losing the current data to save a restore
     is never acceptable.
  3. Open connections to the live database are closed and the WAL is
     checkpointed, so no stale ``-wal`` content can replay over the
     restored file afterwards.
  4. The restore itself uses SQLite's online backup API (backup file ->
     live file), then the live file is integrity-checked.
  5. If the post-restore check fails, the safety copy is restored back
     (rollback) and the failure is reported with the rollback outcome.

Returns ``{'success': bool, 'message': str, 'safety_backup_file': str |
None, 'restored_file': str | None}``. ``success`` is True only after
step 4's verification passed.
"""
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

import settings
from backup_module.integrity import copy_database, verify_backup

logger = logging.getLogger(__name__)


def _resolve(db_path, backup_dir):
    db_path = Path(db_path) if db_path else Path(settings.DATABASE_PATH)
    backup_dir = (Path(backup_dir) if backup_dir
                  else Path(settings.DATABASE_BACKUP_DIR))
    return db_path, backup_dir


def _close_live_connections(db_path, db_manager=None):
    """Close any open connection to the live DB and checkpoint its WAL.

    Only closes connections this process owns (the ``db.get_db()``
    singleton, or an explicitly passed manager). Never creates a new
    DatabaseManager just to close it -- that would create the DB file.
    """
    managers = []
    if db_manager is not None:
        managers.append(db_manager)
    try:
        import db as db_module
        singleton = getattr(db_module, '_legacy_db_instance', None)
        if singleton is not None and singleton not in managers:
            managers.append(singleton)
    except Exception:
        pass
    for manager in managers:
        try:
            manager.close()
        except Exception as e:
            logger.warning("Could not close live DB connection: %s", e)
    # Checkpoint + clean close through a throwaway connection so the
    # -wal file is merged and removed before the file is replaced.
    if db_path.exists():
        try:
            conn = sqlite3.connect(str(db_path), timeout=30.0)
            try:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                conn.commit()
            finally:
                conn.close()
        except sqlite3.Error as e:
            logger.warning("WAL checkpoint before restore failed: %s", e)
        for suffix in ("-wal", "-shm"):
            try:
                Path(str(db_path) + suffix).unlink(missing_ok=True)
            except OSError:
                pass


def _restore_file(source_path, dest_path):
    """Replace dest DB content with source DB content via the backup API,
    then verify the result. Returns (ok, reason)."""
    copy_database(source_path, dest_path)
    check = verify_backup(dest_path)
    if not check['valid']:
        return False, check['reason']
    return True, ''


def restore_backup(backup_file, db_path=None, backup_dir=None,
                   db_manager=None, make_safety_copy=True):
    """Restore the live database from ``backup_file``.

    ``db_path``/``backup_dir`` default to settings. ``db_manager`` (a
    DatabaseManager for the live DB) is closed before restoring when
    given; otherwise the ``db.get_db()`` singleton is closed if it
    exists. Pass ``make_safety_copy=False`` only when the live DB does
    not exist yet (nothing to save).
    """
    backup_file = Path(backup_file)
    db_path, backup_dir = _resolve(db_path, backup_dir)

    check = verify_backup(backup_file)
    if not check['valid']:
        message = (f"ব্যাকআপ নষ্ট, রিস্টোর করা হয়নি / backup is corrupt,"
                   f" restore refused: {check['reason']}")
        logger.error(message)
        return {'success': False, 'message': message,
                'safety_backup_file': None, 'restored_file': None}

    safety_file = None
    if make_safety_copy and db_path.exists() and db_path.stat().st_size > 0:
        try:
            backup_dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            message = (f"সেফটি কপির ফোল্ডার তৈরি যায়নি / cannot create"
                       f" backup directory {backup_dir}: {e}")
            return {'success': False, 'message': message,
                    'safety_backup_file': None, 'restored_file': None}
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safety_file = backup_dir / f"pre_restore_{stamp}.db"
        try:
            copy_database(db_path, safety_file)
        except (sqlite3.Error, OSError) as e:
            message = (f"বর্তমান ডাটাবেসের সেফটি কপি ব্যর্থ, রিস্টোর বন্ধ /"
                       f" safety copy of current database failed,"
                       f" restore aborted: {e}")
            logger.error(message)
            return {'success': False, 'message': message,
                    'safety_backup_file': None, 'restored_file': None}
        safety_check = verify_backup(safety_file)
        if not safety_check['valid']:
            message = (f"সেফটি কপি যাচাই ব্যর্থ, রিস্টোর বন্ধ / safety copy"
                       f" verification failed, restore aborted:"
                       f" {safety_check['reason']}")
            logger.error(message)
            try:
                safety_file.unlink(missing_ok=True)
            except OSError:
                pass
            return {'success': False, 'message': message,
                    'safety_backup_file': None, 'restored_file': None}

    _close_live_connections(db_path, db_manager=db_manager)

    try:
        ok, reason = _restore_file(backup_file, db_path)
    except (sqlite3.Error, OSError) as e:
        ok, reason = False, str(e)
    if not ok:
        message = (f"রিস্টোর ব্যর্থ / restore failed: {reason}")
        logger.error(message)
        if safety_file is not None:
            try:
                _close_live_connections(db_path, db_manager=db_manager)
                rolled_back, rb_reason = _restore_file(safety_file, db_path)
                if rolled_back:
                    message += " (আগের ডাটাবেস ফিরিয়ে দেওয়া হয়েছে / previous database rolled back)"
                else:
                    message += (f" (রোলব্যাকও ব্যর্থ / rollback also failed: {rb_reason};"
                                f" সেফটি কপি আছে: {safety_file})")
            except (sqlite3.Error, OSError) as e:
                message += (f" (রোলব্যাকও ব্যর্থ / rollback also failed: {e};"
                            f" সেফটি কপি আছে: {safety_file})")
        return {'success': False, 'message': message,
                'safety_backup_file': str(safety_file) if safety_file else None,
                'restored_file': None}

    logger.info("Backup restored: %s -> %s (safety copy: %s)",
                backup_file, db_path, safety_file)
    return {'success': True,
            'message': 'ব্যাকআপ রিস্টোর হয়েছে / Backup restored',
            'safety_backup_file': str(safety_file) if safety_file else None,
            'restored_file': str(db_path)}
