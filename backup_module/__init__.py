# Python Package (Step 6: real local backup / restore / scheduler)
#
# Step 8 auto-start wiring: importing this package starts the daily
# backup scheduler once per process — but ONLY when the app runs in
# production (ENVIRONMENT=production, the real POS default) or when
# SMARTSHOP_AUTO_BACKUP=1 is set. Test/development imports never spawn
# a thread. The attempt is guarded so a scheduler failure can never
# break the import (or app startup); see
# ``backup_module.scheduler.ensure_auto_backup_started``. ``main()``
# does not import the scheduler, so it is intentionally NOT edited
# here — this import-time wiring is the auto-start path, and ``main()``
# may additionally call ``ensure_auto_backup_started()`` explicitly
# right after login for an earlier start.
from backup_module.backup import BackupManager, get_backup_manager
from backup_module.cloud_backup import CloudBackupUploader
from backup_module.integrity import copy_database, verify_backup
from backup_module.restore import restore_backup
from backup_module.scheduler import (
    BackupScheduler,
    _maybe_auto_start_on_import,
    ensure_auto_backup_started,
    get_scheduler,
    start_daily_backup_scheduler,
)

__all__ = [
    'BackupManager', 'get_backup_manager', 'CloudBackupUploader',
    'copy_database',
    'verify_backup', 'restore_backup', 'BackupScheduler', 'get_scheduler',
    'start_daily_backup_scheduler', 'ensure_auto_backup_started',
]

try:
    _maybe_auto_start_on_import()
except Exception:
    # Auto-start must never break importing the backup package.
    pass
