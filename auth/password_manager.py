"""
SmartShop POS - Password Management
পাসওয়ার্ড চেঞ্জ এবং ফার্স্ট-লগইন ফোর্স করা
"""
import logging
from db import get_db
from utils import hash_password, verify_password, get_current_datetime

logger = logging.getLogger(__name__)


class PasswordManager:
    """পাসওয়ার্ড ম্যানেজমেন্ট এবং ফার্স্ট-লগইন ট্র্যাকিং"""

    def __init__(self):
        self.db = get_db()

    def is_first_login(self, user_id) -> bool:
        """
        যাচাই করুন ব্যবহারকারী প্রথমবার login করছে কিনা

        Args:
            user_id: ইউজার আইডি

        Returns:
            bool: True যদি প্রথম login
        """
        try:
            # password_changed_at NULL মানে প্রথম login
            query = "SELECT password_changed_at FROM users WHERE id = ?"
            user = self.db.fetch_one(query, (user_id,))

            if not user:
                return False

            # password_changed_at NULL হলে প্রথম login
            return user['password_changed_at'] is None

        except Exception as e:
            logger.error(f"Error checking first login: {e}")
            return False

    def change_password(self, user_id, old_password, new_password) -> dict:
        """
        ইউজারের পাসওয়ার্ড চেঞ্জ করুন (পুরাতন পাসওয়ার্ড verify সহ)

        Args:
            user_id: ইউজার আইডি
            old_password: বর্তমান পাসওয়ার্ড
            new_password: নতুন পাসওয়ার্ড

        Returns:
            dict: সাফল্য/ব্যর্থতা সহ message
        """
        try:
            # ইউজার পান
            query = "SELECT * FROM users WHERE id = ?"
            user = self.db.fetch_one(query, (user_id,))

            if not user:
                logger.warning(f"Password change attempt for non-existent user: {user_id}")
                return {'success': False, 'message': 'ইউজার পাওয়া যায়নি'}

            # পুরাতন পাসওয়ার্ড verify করুন
            if not verify_password(old_password, user['password']):
                logger.warning(f"Failed password change for user: {user['username']} (wrong old password)")
                return {'success': False, 'message': 'বর্তমান পাসওয়ার্ড ভুল'}

            # নতুন পাসওয়ার্ড hash করুন
            hashed_new_password = hash_password(new_password)

            # পাসওয়ার্ড update করুন
            update_query = """
                UPDATE users
                SET password = ?, password_changed_at = ?
                WHERE id = ?
            """
            self.db.execute(
                update_query,
                (hashed_new_password, get_current_datetime(), user_id)
            )

            logger.info(f"Password changed successfully for user: {user['username']}")
            return {'success': True, 'message': 'পাসওয়ার্ড সফলভাবে চেঞ্জ হয়েছে'}

        except Exception as e:
            logger.error(f"Error changing password: {e}")
            return {'success': False, 'message': 'পাসওয়ার্ড চেঞ্জ করা যায়নি'}

    def force_password_change(self, user_id, new_password) -> dict:
        """
        Admin দ্বারা ফোর্সড পাসওয়ার্ড চেঞ্জ (admin account এ ব্যবহৃত)

        Args:
            user_id: ইউজার আইডি
            new_password: নতুন পাসওয়ার্ড

        Returns:
            dict: সাফল্য/ব্যর্থতা সহ message
        """
        try:
            # নতুন পাসওয়ার্ড hash করুন
            hashed_password = hash_password(new_password)

            # পাসওয়ার্ড update করুন (প্রথম login mark করুন)
            update_query = """
                UPDATE users
                SET password = ?, password_changed_at = ?
                WHERE id = ?
            """
            self.db.execute(
                update_query,
                (hashed_password, get_current_datetime(), user_id)
            )

            logger.info(f"Password force-changed for user ID: {user_id}")
            return {'success': True, 'message': 'পাসওয়ার্ড সফলভাবে সেট করা হয়েছে'}

        except Exception as e:
            logger.error(f"Error force changing password: {e}")
            return {'success': False, 'message': 'পাসওয়ার্ড সেট করা যায়নি'}

    def mark_password_changed(self, user_id) -> bool:
        """
        ইউজারকে পাসওয়ার্ড চেঞ্জ হিসেবে মার্ক করুন (প্রথম login pass করার জন্য)

        Args:
            user_id: ইউজার আইডি

        Returns:
            bool: সফল হলে True
        """
        try:
            update_query = """
                UPDATE users
                SET password_changed_at = ?
                WHERE id = ? AND password_changed_at IS NULL
            """
            self.db.execute(
                update_query,
                (get_current_datetime(), user_id)
            )
            return True

        except Exception as e:
            logger.error(f"Error marking password as changed: {e}")
            return False

    def reset_password_to_default(self, user_id, default_password) -> dict:
        """
        ইউজারের পাসওয়ার্ড ডিফল্টে রিসেট করুন (admin function)

        Args:
            user_id: ইউজার আইডি
            default_password: ডিফল্ট পাসওয়ার্ড

        Returns:
            dict: সাফল্য/ব্যর্থতা সহ message
        """
        try:
            # নতুন পাসওয়ার্ড hash করুন
            hashed_password = hash_password(default_password)

            # পাসওয়ার্ড রিসেট করুন (প্রথম login আবার force করুন)
            update_query = """
                UPDATE users
                SET password = ?, password_changed_at = NULL
                WHERE id = ?
            """
            self.db.execute(
                update_query,
                (hashed_password, user_id)
            )

            logger.info(f"Password reset to default for user ID: {user_id}")
            return {'success': True, 'message': 'পাসওয়ার্ড ডিফল্টে রিসেট করা হয়েছে'}

        except Exception as e:
            logger.error(f"Error resetting password: {e}")
            return {'success': False, 'message': 'পাসওয়ার্ড রিসেট করা যায়নি'}

    def get_password_info(self, user_id) -> dict:
        """
        ইউজারের পাসওয়ার্ড সম্পর্কিত তথ্য পান

        Args:
            user_id: ইউজার আইডি

        Returns:
            dict: পাসওয়ার্ড তথ্য
        """
        try:
            query = """
                SELECT id, username, password_changed_at,
                       password_changed_at IS NULL as needs_password_change
                FROM users WHERE id = ?
            """
            user = self.db.fetch_one(query, (user_id,))

            if not user:
                return {}

            return {
                'user_id': user['id'],
                'username': user['username'],
                'password_changed_at': user['password_changed_at'],
                'needs_password_change': bool(user['needs_password_change'])
            }

        except Exception as e:
            logger.error(f"Error getting password info: {e}")
            return {}


# Global instance
_password_manager = None


def get_password_manager():
    """গ্লোবাল PasswordManager পান"""
    global _password_manager
    if _password_manager is None:
        _password_manager = PasswordManager()
    return _password_manager
