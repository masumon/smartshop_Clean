"""
SmartShop POS - Role Management
রোল এবং পারমিশন ম্যানেজমেন্ট
"""
import logging
from db import get_db
from utils import Messages

logger = logging.getLogger(__name__)

class RoleManager:
    """রোল ম্যানেজমেন্ট ক্লাস"""
    
    def __init__(self):
        self.db = get_db()
    
    def create_role(self, name, description="", permissions=""):
        """নতুন রোল তৈরি করুন"""
        try:
            query = "INSERT INTO roles (name, description, permissions) VALUES (?, ?, ?)"
            self.db.execute(query, (name, description, permissions))
            return {'success': True, 'message': 'রোল তৈরি হয়েছে'}
        except Exception as e:
            logger.error(f"Failed to create role: {e}")
            return {'success': False, 'message': Messages.ERROR_SAVE}
    
    def get_all_roles(self):
        """সকল রোল পান"""
        return self.db.fetch_all("SELECT * FROM roles ORDER BY name")
    
    def get_role(self, role_id):
        """রোল তথ্য পান"""
        return self.db.fetch_one("SELECT * FROM roles WHERE id = ?", (role_id,))

role_manager = RoleManager()
def get_role_manager():
    return role_manager
