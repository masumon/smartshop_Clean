"""Restore Backup"""
import shutil
import settings

def restore_backup(backup_file):
    try:
        shutil.copy2(backup_file, settings.DATABASE_PATH)
        return {'success': True, 'message': 'Backup restored'}
    except Exception as e:
        return {'success': False, 'message': str(e)}
