"""SmartShop POS - Login Manager"""
from db import get_db
from utils import verify_password
from auth.session import get_session_manager
import logging

logger = logging.getLogger(__name__)

class LoginManager:
    def __init__(self):
        self.db = get_db()
        self.session_manager = get_session_manager()
        self._current_user = None
        self._current_session_id = None

    def get_current_user(self):
        """Return the currently logged-in user info or None."""
        return self._current_user

    def get_current_session_id(self):
        """বর্তমান session ID পান"""
        return self._current_session_id

    def login(self, username, password):
        """Authenticate user এবং নতুন session তৈরি করুন"""
        try:
            query = "SELECT * FROM users WHERE username = ? AND is_active = 1"
            user = self.db.fetch_one(query, (username,))

            if not user:
                logger.warning(f"Login attempt with unknown username: {username}")
                return {'success': False, 'message': 'ভুল ইউজারনেম বা পাসওয়ার্ড'}

            # Verify password using bcrypt
            if verify_password(password, user['password']):
                logger.info(f"Successful login: {username}")

                # নতুন session তৈরি করুন
                session_id = self.session_manager.create_session(
                    user_id=user['id'],
                    username=user['username'],
                    full_name=user['full_name'],
                    role_id=user['role_id']
                )

                user_info = {
                    'id': user['id'],
                    'username': user['username'],
                    'full_name': user['full_name'],
                    'email': user['email'] if user['email'] else '',
                    'role_id': user['role_id']
                }
                # store current user এবং session
                self._current_user = user_info
                self._current_session_id = session_id

                return {
                    'success': True,
                    'user': user_info,
                    'session_id': session_id
                }

            logger.warning(f"Failed login attempt for user: {username}")
            return {'success': False, 'message': 'ভুল ইউজারনেম বা পাসওয়ার্ড'}

        except Exception as e:
            logger.error(f"Login error: {e}")
            return {'success': False, 'message': 'লগইন এরর হয়েছে'}

    def logout(self):
        """Current session logout করুন"""
        if self._current_session_id:
            self.session_manager.invalidate_session(self._current_session_id)
            logger.info(f"User logged out: {self._current_user['username'] if self._current_user else 'unknown'}")

        self._current_user = None
        self._current_session_id = None
        return {'success': True, 'message': 'আপনি logout হয়েছেন'}

_login_manager = None

def get_login_manager():
    global _login_manager
    if _login_manager is None:
        _login_manager = LoginManager()
    return _login_manager

# Backwards-compatible convenience methods on module level
def get_current_user():
    lm = get_login_manager()
    return lm._current_user
