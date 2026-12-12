"""SmartShop POS - Login Manager (Step 4)

Offline local login with:
- disabled employees blocked,
- failed-login limit + timed lockout (persisted in
  users.failed_login_attempts / locked_until when those columns exist,
  otherwise in-memory with best-effort DB writes),
- first-login must_change_password flag in the login result,
- audit of login / logout / failed / lock / unlock via core.audit if present.
"""
import logging
import threading
from datetime import timedelta

from auth._common import (
    audit, env_int, must_change_password, now, now_str, parse_datetime,
    update_user_fields, user_columns,
)
from auth.session import get_session_manager
from utils import verify_password

logger = logging.getLogger(__name__)

GENERIC_FAILURE = 'ভুল ইউজারনেম বা পাসওয়ার্ড'


def max_failed_attempts():
    return max(1, env_int(
        ('MAX_FAILED_LOGIN_ATTEMPTS', 'SMARTSHOP_MAX_FAILED_LOGINS',
         'LOGIN_MAX_ATTEMPTS'), 5))


def lockout_minutes():
    return max(1, env_int(
        ('LOGIN_LOCKOUT_MINUTES', 'SMARTSHOP_LOCKOUT_MINUTES'), 15))


class LoginManager:
    def __init__(self, db=None, session_manager=None):
        self._db = db
        self._session_manager = session_manager
        self._current_user = None
        self._current_session_id = None
        # username(lower) -> {'count': int, 'locked_until': datetime|None}
        self._failures = {}
        self._failures_lock = threading.Lock()

    @property
    def db(self):
        if self._db is None:
            from db import get_db
            self._db = get_db()
        return self._db

    @db.setter
    def db(self, value):
        self._db = value

    @property
    def session_manager(self):
        if self._session_manager is None:
            self._session_manager = get_session_manager()
        return self._session_manager

    @session_manager.setter
    def session_manager(self, value):
        self._session_manager = value

    # -- current session ----------------------------------------------------
    def get_current_user(self):
        if self._current_session_id:
            session = self.session_manager.peek_session(self._current_session_id)
            if session is None:
                self._current_user = None
                self._current_session_id = None
        return self._current_user

    def get_current_session_id(self):
        return self._current_session_id

    def is_session_locked(self):
        return bool(self._current_session_id
                    and self.session_manager.is_locked(self._current_session_id))

    def lock_session(self, session_id=None):
        return self.session_manager.lock_session(
            session_id or self._current_session_id)

    def unlock_session(self, password, session_id=None):
        return self.session_manager.unlock_session(
            session_id or self._current_session_id, password,
            verifier=lambda username, pwd: self.verify_credentials(username, pwd))

    # -- lockout bookkeeping --------------------------------------------------
    def _memory_state(self, username):
        return self._failures.setdefault(
            str(username or '').strip().lower(),
            {'count': 0, 'locked_until': None})

    def clear_lockout(self, username):
        if not username:
            return
        with self._failures_lock:
            self._failures.pop(str(username).strip().lower(), None)

    def _locked_until(self, user_row, username):
        candidates = []
        if user_row:
            candidates.append(parse_datetime(user_row.get('locked_until')))
        with self._failures_lock:
            state = self._failures.get(str(username or '').strip().lower())
            if state:
                candidates.append(state.get('locked_until'))
        future = [c for c in candidates if c and c > now()]
        return max(future) if future else None

    def _record_failure(self, user_row, username):
        """Increment failure count; lock at the limit. Returns result extras."""
        limit = max_failed_attempts()
        columns = user_columns(self.db)
        db_count = 0
        if user_row and 'failed_login_attempts' in columns:
            try:
                db_count = int(user_row.get('failed_login_attempts') or 0)
            except (TypeError, ValueError):
                db_count = 0
        with self._failures_lock:
            state = self._memory_state(username)
            # DB count (when persisted) and memory count: take the larger so
            # a restart or a missing column cannot reset the limit.
            state['count'] = max(state['count'], db_count) + 1
            count = state['count']
            locked_until = None
            if count >= limit:
                locked_until = now() + timedelta(minutes=lockout_minutes())
                state['locked_until'] = locked_until
        if user_row:
            fields = {'failed_login_attempts': count}
            if locked_until:
                fields['locked_until'] = locked_until.strftime('%Y-%m-%d %H:%M:%S')
            update_user_fields(self.db, user_row['id'], fields)
        extras = {
            'failed_attempts': count,
            'attempts_remaining': max(0, limit - count),
            'locked': bool(locked_until),
        }
        if locked_until:
            extras['locked_until'] = locked_until.strftime('%Y-%m-%d %H:%M:%S')
            extras['lockout_minutes'] = lockout_minutes()
        return extras

    def _reset_failures(self, user_row, username):
        self.clear_lockout(username)
        if user_row:
            update_user_fields(self.db, user_row['id'], {
                'failed_login_attempts': 0,
                'locked_until': None,
                'last_login_at': now_str(),
            })

    # -- authentication -------------------------------------------------------
    def _fetch_user(self, username):
        return self.db.fetch_one(
            "SELECT u.*, r.name AS role_name, r.permissions AS role_permissions "
            "FROM users u LEFT JOIN roles r ON u.role_id = r.id "
            "WHERE u.username = ?", (username,))

    def _user_info(self, user):
        from auth.permissions import canonical_role_name, parse_permissions
        role_name = canonical_role_name(user.get('role_name'))
        if user.get('role_permissions'):
            permissions = parse_permissions(user['role_permissions'])
        else:
            from auth.permissions import DEFAULT_ROLE_PERMISSIONS
            permissions = list(DEFAULT_ROLE_PERMISSIONS.get(role_name, []))
        must_change = must_change_password(user)
        return {
            'id': user['id'],
            'username': user['username'],
            'full_name': user['full_name'],
            'email': user.get('email') or '',
            'phone': user.get('phone') or '',
            'role_id': user.get('role_id'),
            'role_name': role_name,
            'role': role_name,
            'permissions': permissions,
            'must_change_password': must_change,
        }

    def verify_credentials(self, username, password):
        """Authenticate without creating a session (used for unlock).

        Applies the same disabled/lockout rules as login().
        """
        username = str(username or '').strip()
        try:
            try:
                from auth.role import get_role_manager
                get_role_manager().ensure_default_roles()
            except Exception:
                pass
            user = self._fetch_user(username) if username else None

            locked_until = self._locked_until(user, username)
            if locked_until:
                audit('login_failed',
                      actor_id=user['id'] if user else None,
                      actor_username=username, target_type='user',
                      target_id=user['id'] if user else None,
                      details={'reason': 'locked'})
                return {'success': False, 'message': 'অ্যাকাউন্ট লক আছে; কিছুক্ষণ পরে চেষ্টা করুন',
                        'error': 'account_locked', 'locked': True,
                        'locked_until': locked_until.strftime('%Y-%m-%d %H:%M:%S')}

            if not user:
                extras = self._record_failure(None, username)
                audit('login_failed', actor_username=username,
                      details={'reason': 'unknown_user'})
                return {'success': False, 'message': GENERIC_FAILURE,
                        'error': 'invalid_credentials', **extras}

            if not user.get('is_active'):
                audit('login_failed', actor_id=user['id'],
                      actor_username=username, target_type='user',
                      target_id=user['id'], details={'reason': 'disabled'})
                return {'success': False, 'message': GENERIC_FAILURE,
                        'error': 'account_disabled', 'locked': False}

            if not password or not verify_password(password, user['password']):
                extras = self._record_failure(user, username)
                audit('login_failed', actor_id=user['id'],
                      actor_username=username, target_type='user',
                      target_id=user['id'],
                      details={'reason': 'wrong_password',
                               'failed_attempts': extras['failed_attempts']})
                if extras.get('locked'):
                    audit('account_locked', actor_id=user['id'],
                          actor_username=username, target_type='user',
                          target_id=user['id'],
                          details={'locked_until': extras.get('locked_until')})
                    return {'success': False,
                            'message': 'অনেকবার ভুল পাসওয়ার্ড; অ্যাকাউন্ট লক হয়েছে',
                            'error': 'account_locked', **extras}
                return {'success': False, 'message': GENERIC_FAILURE,
                        'error': 'invalid_credentials', **extras}

            self._reset_failures(user, username)
            return {'success': True, 'user': self._user_info(user),
                    'must_change_password': must_change_password(user)}
        except Exception as e:
            logger.error(f"Login error: {e}")
            return {'success': False, 'message': 'লগইন এরর হয়েছে',
                    'error': 'login_error'}

    def login(self, username, password):
        """Authenticate user এবং নতুন session তৈরি করুন"""
        result = self.verify_credentials(username, password)
        if not result.get('success'):
            return result
        user_info = result['user']
        session_id = self.session_manager.create_session(
            user_id=user_info['id'],
            username=user_info['username'],
            full_name=user_info['full_name'],
            role_id=user_info['role_id'],
            role_name=user_info['role_name'],
            must_change_password=user_info['must_change_password'],
        )
        self._current_user = user_info
        self._current_session_id = session_id
        audit('login', actor_id=user_info['id'],
              actor_username=user_info['username'], target_type='user',
              target_id=user_info['id'],
              details={'role': user_info['role_name']})
        logger.info(f"Successful login: {user_info['username']}")
        return {
            'success': True,
            'user': user_info,
            'session_id': session_id,
            'must_change_password': user_info['must_change_password'],
            'requires_password_change': user_info['must_change_password'],
        }

    def change_password(self, old_password, new_password, user_id=None):
        """Change own password; clears the first-login flag everywhere."""
        target_id = user_id or (self._current_user or {}).get('id')
        if not target_id:
            return {'success': False, 'message': 'লগইন করা নেই'}
        from auth.password_manager import get_password_manager
        result = get_password_manager().change_password(
            target_id, old_password, new_password)
        if result.get('success'):
            if self._current_session_id:
                self.session_manager.set_must_change_password(
                    self._current_session_id, False)
            if self._current_user and self._current_user.get('id') == target_id:
                self._current_user['must_change_password'] = False
        return result

    def logout(self, session_id=None):
        """Current (or given) session logout করুন"""
        target = session_id or self._current_session_id
        username = (self._current_user or {}).get('username')
        user_id = (self._current_user or {}).get('id')
        if target:
            session = self.session_manager.peek_session(target)
            if session:
                username = session.username
                user_id = session.user_id
            self.session_manager.invalidate_session(target)
        audit('logout', actor_id=user_id, actor_username=username,
              target_type='user', target_id=user_id)
        if target == self._current_session_id:
            self._current_user = None
            self._current_session_id = None
        return {'success': True, 'message': 'আপনি logout হয়েছেন'}


_login_manager = None


def get_login_manager():
    global _login_manager
    if _login_manager is None:
        _login_manager = LoginManager()
    return _login_manager


def reset_login_manager():
    global _login_manager
    _login_manager = None


def get_current_user():
    return get_login_manager().get_current_user()
