"""
SmartShop POS - User Management
ইউজার CRUD অপারেশন - Input validation সহ
"""
import logging
from db import get_db
from utils import (
    hash_password, Messages, get_current_datetime,
    validate_username, validate_password, validate_email
)

logger = logging.getLogger(__name__)

class UserManager:
    """ইউজার ম্যানেজমেন্ট ক্লাস"""
    
    def __init__(self):
        self.db = get_db()
    
    def create_user(self, username, password, full_name, email=None, phone=None, role_id=None):
        """
        নতুন ইউজার তৈরি করুন
        """
        try:
            # Input validation
            username_validation = validate_username(username)
            if username_validation is not True:
                return {'success': False, 'message': username_validation}

            password_validation = validate_password(password)
            if password_validation is not True:
                return {'success': False, 'message': password_validation}

            if email:
                email_validation = validate_email(email)
                if email_validation is not True:
                    return {'success': False, 'message': email_validation}

            # Check if username exists
            existing = self.db.fetch_one("SELECT id FROM users WHERE username = ?", (username,))
            if existing:
                return {'success': False, 'message': 'এই ইউজারনেম ইতিমধ্যে আছে'}

            # Hash password
            hashed_password = hash_password(password)

            # Insert user
            query = """
                INSERT INTO users (username, password, full_name, email, phone, role_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """
            self.db.execute(query, (username, hashed_password, full_name, email, phone, role_id, get_current_datetime()))

            return {'success': True, 'message': 'ইউজার সফলভাবে তৈরি হয়েছে'}

        except Exception as e:
            logger.error(f"Failed to create user: {e}")
            return {'success': False, 'message': Messages.ERROR_SAVE}
    
    def update_user(self, user_id, **kwargs):
        """ইউজার আপডেট করুন"""
        try:
            # Input validation for email if provided
            if 'email' in kwargs and kwargs['email']:
                email_validation = validate_email(kwargs['email'])
                if email_validation is not True:
                    return {'success': False, 'message': email_validation}

            # Build update query dynamically
            update_fields = []
            values = []

            allowed_fields = ['full_name', 'email', 'phone', 'role_id', 'is_active']

            for field in allowed_fields:
                if field in kwargs:
                    update_fields.append(f"{field} = ?")
                    values.append(kwargs[field])

            if not update_fields:
                return {'success': False, 'message': 'কোন ফিল্ড আপডেট করার নেই'}

            update_fields.append("updated_at = ?")
            values.append(get_current_datetime())
            values.append(user_id)

            query = f"UPDATE users SET {', '.join(update_fields)} WHERE id = ?"
            self.db.execute(query, tuple(values))

            return {'success': True, 'message': Messages.SUCCESS_UPDATE}

        except Exception as e:
            logger.error(f"Failed to update user: {e}")
            return {'success': False, 'message': Messages.ERROR_UPDATE}
    
    def delete_user(self, user_id):
        """ইউজার মুছে ফেলুন (soft delete)"""
        try:
            query = "UPDATE users SET is_active = 0, updated_at = ? WHERE id = ?"
            self.db.execute(query, (get_current_datetime(), user_id))
            return {'success': True, 'message': Messages.SUCCESS_DELETE}
        
        except Exception as e:
            logger.error(f"Failed to delete user: {e}")
            return {'success': False, 'message': Messages.ERROR_DELETE}
    
    def get_user(self, user_id):
        """ইউজার তথ্য পান"""
        query = """
            SELECT u.*, r.name as role_name
            FROM users u
            LEFT JOIN roles r ON u.role_id = r.id
            WHERE u.id = ?
        """
        return self.db.fetch_one(query, (user_id,))
    
    def get_all_users(self, include_inactive=False):
        """সকল ইউজার পান"""
        query = """
            SELECT u.*, r.name as role_name
            FROM users u
            LEFT JOIN roles r ON u.role_id = r.id
        """
        
        if not include_inactive:
            query += " WHERE u.is_active = 1"
        
        query += " ORDER BY u.created_at DESC"
        
        return self.db.fetch_all(query)
    
    def search_users(self, keyword):
        """ইউজার খুঁজুন"""
        query = """
            SELECT u.*, r.name as role_name
            FROM users u
            LEFT JOIN roles r ON u.role_id = r.id
            WHERE (u.username LIKE ? OR u.full_name LIKE ? OR u.email LIKE ?)
            AND u.is_active = 1
            ORDER BY u.full_name
        """
        search_term = f"%{keyword}%"
        return self.db.fetch_all(query, (search_term, search_term, search_term))
    
    def get_user_stats(self, user_id):
        """ইউজার স্ট্যাটিস্টিক্স পান"""
        # Sales count
        sales_query = "SELECT COUNT(*) as count FROM sales WHERE user_id = ?"
        sales_result = self.db.fetch_one(sales_query, (user_id,))
        
        # Total sales amount
        amount_query = "SELECT SUM(total_amount) as total FROM sales WHERE user_id = ?"
        amount_result = self.db.fetch_one(amount_query, (user_id,))
        
        return {
            'total_sales': sales_result['count'] if sales_result else 0,
            'total_amount': amount_result['total'] if amount_result and amount_result['total'] else 0
        }

# Global user manager instance
user_manager = UserManager()

def get_user_manager():
    """Global user manager পান"""
    return user_manager
