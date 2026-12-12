"""Auto Backup (Step 6, real implementation).

``run_auto_backup()`` creates one verified automatic backup right now.
``run_daily_backup_if_due()`` creates one only when the daily backup is
due (see backup_module.scheduler.should_run_now) -- this is what the
daily scheduler calls, so a backup is never skipped silently and never
run twice in the same day.
"""
import logging

logger = logging.getLogger(__name__)


def is_auto_backup_enabled():
    import settings
    return bool(getattr(settings, 'BACKUP_ENABLED', True))


def run_auto_backup(manager=None):
    """Create one automatic backup now. Returns the BackupManager result
    dict (``success`` True only for a verified backup file)."""
    if manager is None:
        from backup_module.backup import BackupManager
        manager = BackupManager()
    result = manager.create_backup(kind='auto')
    if result.get('success'):
        logger.info("Auto backup done: %s", result.get('backup_file'))
    else:
        logger.error("Auto backup failed: %s", result.get('message'))
    return result


def run_daily_backup_if_due(manager=None, now=None):
    """Run the daily backup only if it is due.

    Returns ``{'ran': bool, 'result': dict | None, 'reason': str}``.
    ``ran`` is False (with a reason) when auto backup is disabled or
    today's backup already succeeded -- that is not a failure.
    """
    from backup_module.scheduler import BackupScheduler
    scheduler = BackupScheduler(manager=manager)
    return scheduler.run_once_if_due(now=now)
