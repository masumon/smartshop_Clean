"""
SmartShop POS - Password Management (Step 4)
পাসওয়ার্ড চেঞ্জ এবং ফার্স্ট-লগইন ফোর্স করা

Works whether or not the Step 4 users columns exist yet: only columns that
are present are written (must_change_password / failed_login_attempts /
locked_until cleared alongside password_changed_at).
"""
import logging

from auth._common import audit, must_change_password, now_str, update_user_fields
from utils import hash_password, validate_password, verify_password

logger = logging.getLogger(__name__)


class PasswordManager:
    """পাসওয়ার্ড ম্যানেজমেন্ট এবং ফার্স্ট-লগইন ট্র্যাকিং"""

    def __init__(self, db=None):
        self._db = db

    @property
    def db(self):
        if self._db is None:
            from db import get_db
            self._db = get_db()
        return self._db

    @db.setter
    def db(self, value):
        self._db = value

    def _get_user(self, user_id):
        return self.db.fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))

    def is_first_login(self, user_id) -> bool:
        """True when the employee must still change their password."""
        try:
            user = self._get_user(user_id)
            return must_change_password(user) if user else False
        except Exception as e:
            logger.error(f"Error checking first login: {e}")
            return False

    # Alias matching the Step 4 flag name.
    def must_change_password(self, user_id) -> bool:
        return self.is_first_login(user_id)

    def _validate_new_password(self, new_password):
        validation = validate_password(new_password or '')
        if validation is not True:
            return validation if isinstance(validation, str) else 'দুর্বল পাসওয়ার্ড'
        return None

    def _set_password(self, user, new_password, force_change=False):
        fields = {'password': hash_password(new_password)}
        if force_change:
            # Admin reset: employee must change it at next login.
            fields['password_changed_at'] = None
            fields['must_change_password'] = 1
        else:
            fields['password_changed_at'] = now_str()
            fields['must_change_password'] = 0
        fields['failed_login_attempts'] = 0
        fields['locked_until'] = None
        update_user_fields(self.db, user['id'], fields)

    def change_password(self, user_id, old_password, new_password) -> dict:
        """ইউজারের পাসওয়ার্ড চেঞ্জ করুন (পুরাতন পাসওয়ার্ড verify সহ)"""
        try:
            user = self._get_user(user_id)
            if not user:
                return {'success': False, 'message': 'ইউজার পাওয়া যায়নি'}
            if not user.get('is_active'):
                return {'success': False, 'message': 'অ্যাকাউন্ট বন্ধ আছে'}
            if not verify_password(old_password or '', user['password']):
                audit('password_change_failed', actor_id=user_id,
                      actor_username=user.get('username'),
                      target_type='user', target_id=user_id)
                return {'success': False, 'message': 'বর্তমান পাসওয়ার্ড ভুল'}
            error = self._validate_new_password(new_password)
            if error:
                return {'success': False, 'message': error}
            if verify_password(new_password, user['password']):
                return {'success': False,
                        'message': 'নতুন পাসওয়ার্ড পুরনো পাসওয়ার্ডের মতো হতে পারবে না'}
            self._set_password(user, new_password, force_change=False)
            audit('password_change', actor_id=user_id,
                  actor_username=user.get('username'),
                  target_type='user', target_id=user_id)
            logger.info(f"Password changed successfully for user: {user['username']}")
            return {'success': True, 'message': 'পাসওয়ার্ড সফলভাবে চেঞ্জ হয়েছে',
                    'must_change_password': False}
        except Exception as e:
            logger.error(f"Error changing password: {e}")
            return {'success': False, 'message': 'পাসওয়ার্ড চেঞ্জ করা যায়নি'}

    def force_password_change(self, user_id, new_password,
                              actor_id=None, actor_username=None) -> dict:
        """Admin sets a password; employee must change it at next login."""
        try:
            user = self._get_user(user_id)
            if not user:
                return {'success': False, 'message': 'ইউজার পাওয়া যায়নি'}
            error = self._validate_new_password(new_password)
            if error:
                return {'success': False, 'message': error}
            self._set_password(user, new_password, force_change=True)
            audit('password_reset', actor_id=actor_id,
                  actor_username=actor_username,
                  target_type='user', target_id=user_id,
                  details={'username': user.get('username')})
            return {'success': True, 'message': 'পাসওয়ার্ড সফলভাবে সেট করা হয়েছে',
                    'must_change_password': True}
        except Exception as e:
            logger.error(f"Error force changing password: {e}")
            return {'success': False, 'message': 'পাসওয়ার্ড সেট করা যায়নি'}

    def mark_password_changed(self, user_id) -> bool:
        try:
            return update_user_fields(self.db, user_id, {
                'password_changed_at': now_str(),
                'must_change_password': 0,
            })
        except Exception as e:
            logger.error(f"Error marking password as changed: {e}")
            return False

    def reset_password_to_default(self, user_id, default_password,
                                  actor_id=None, actor_username=None) -> dict:
        """Admin reset (first-login change forced again)."""
        result = self.force_password_change(
            user_id, default_password, actor_id=actor_id,
            actor_username=actor_username)
        if result.get('success'):
            result['message'] = 'পাসওয়ার্ড ডিফল্টে রিসেট করা হয়েছে'
        return result

    def get_password_info(self, user_id) -> dict:
        try:
            user = self._get_user(user_id)
            if not user:
                return {}
            needs = must_change_password(user)
            return {
                'user_id': user['id'],
                'username': user['username'],
                'password_changed_at': user.get('password_changed_at'),
                'needs_password_change': needs,
                'must_change_password': needs,
            }
        except Exception as e:
            logger.error(f"Error getting password info: {e}")
            return {}


_password_manager = None


def get_password_manager():
    global _password_manager
    if _password_manager is None:
        _password_manager = PasswordManager()
    return _password_manager
