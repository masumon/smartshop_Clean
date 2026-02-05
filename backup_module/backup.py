"""SmartShop POS - Backup System"""
import shutil
from pathlib import Path
from db import get_db
from utils import get_current_datetime
import settings

class BackupManager:
    def __init__(self):
        self.db = get_db()
    
    def create_backup(self):
        try:
            backup_dir = settings.DATABASE_BACKUP_DIR
            backup_dir.mkdir(parents=True, exist_ok=True)
            
            timestamp = get_current_datetime().replace(':', '-').replace(' ', '_')
            backup_file = backup_dir / f"backup_{timestamp}.db"
            
            shutil.copy2(settings.DATABASE_PATH, backup_file)
            
            file_size = backup_file.stat().st_size
            self.db.execute("INSERT INTO backup_logs (backup_file, backup_size, status, created_at) VALUES (?, ?, ?, ?)", (str(backup_file), file_size, 'success', get_current_datetime()))
            
            return {'success': True, 'backup_file': str(backup_file)}
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    def get_backup_list(self):
        return self.db.fetch_all("SELECT * FROM backup_logs ORDER BY created_at DESC")


_backup_manager = None

def get_backup_manager():
    """ব্যাকআপ ম্যানেজার পান"""
    global _backup_manager
    if _backup_manager is None:
        _backup_manager = BackupManager()
    return _backup_manager
