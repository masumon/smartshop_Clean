"""Auto Backup"""
from backup_module.backup import BackupManager

def run_auto_backup():
    manager = BackupManager()
    return manager.create_backup()
