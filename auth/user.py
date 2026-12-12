"""
SmartShop POS - User / Employee Management (Step 4)

Every employee has their own ID/account.  Admin creates, disables, enables
and resets employees; a disabled employee cannot log in (enforced in
auth.login) and their live sessions are invalidated on disable.  New and
reset accounts must change their password at first login.  Password hashes
are never returned to callers.
"""
import logging

from auth._common import (
    audit, must_change_password, now_str, update_user_fields, user_columns,
)
from auth.role import RoleManager, get_role_manager
from utils import (
    Messages, get_current_datetime, hash_password, validate_email,
    validate_password, validate_username,
)

logger = logging.getLogger(__name__)


def _public_user(row):
    if not row:
        return None
    user = dict(row)
    user.pop('password', None)
    user['role'] = user.get('role_name')
    user['must_change_password'] = must_change_password(row)
    user['is_active'] = bool(user.get('is_active'))
    return user


class UserManager:
    """ইউজার ম্যানেজমেন্ট ক্লাস"""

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

    # -- helpers ------------------------------------------------------------
    def _role_manager(self):
        return RoleManager(self._db) if self._db is not None else get_role_manager()

    def _resolve_role_id(self, role_id=None, role=None):
        candidate = role_id if role_id is not None else role
        if candidate is None or candidate == '':
            # Least-privilege default for a new employee account.
            candidate = 'Viewer'
        return self._role_manager().resolve_role_id(candidate)

    def _is_last_active_admin(self, user_id):
        row = self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM users u JOIN roles r ON u.role_id = r.id "
            "WHERE r.name = 'Admin' AND u.is_active = 1 AND u.id != ?",
            (user_id,))
        target = self.db.fetch_one(
            "SELECT r.name AS role_name FROM users u "
            "LEFT JOIN roles r ON u.role_id = r.id WHERE u.id = ?", (user_id,))
        return bool(target and target.get('role_name') == 'Admin'
                    and row and row.get('c') == 0)

    # -- create -------------------------------------------------------------
    def create_user(self, username, password, full_name, email=None, phone=None,
                    role_id=None, role=None, must_change_password=True,
                    actor_id=None, actor_username=None):
        """নতুন কর্মচারী অ্যাকাউন্ট তৈরি করুন (own ID, first-login change)."""
        try:
            username = str(username or '').strip()
            username_validation = validate_username(username)
            if username_validation is not True:
                return {'success': False, 'message': username_validation}
            password_validation = validate_password(password or '')
            if password_validation is not True:
                return {'success': False, 'message': password_validation}
            if email and validate_email(email) is not True:
                return {'success': False, 'message': 'সঠিক ইমেইল দিন'}
            if self.db.fetch_one("SELECT id FROM users WHERE username = ?",
                                 (username,)):
                return {'success': False, 'message': 'এই ইউজারনেম ইতিমধ্যে আছে'}
            resolved_role_id = self._resolve_role_id(role_id, role)
            if resolved_role_id is None:
                return {'success': False, 'message': 'রোল পাওয়া যায়নি'}

            columns = user_columns(self.db)
            fields = {
                'username': username,
                'password': hash_password(password),
                'full_name': full_name,
                'email': email,
                'phone': phone,
                'role_id': resolved_role_id,
                'is_active': 1,
                'created_at': get_current_datetime(),
                # NULL password_changed_at == first login (legacy semantics);
                # set it only when no forced change is wanted.
                'password_changed_at': None if must_change_password else now_str(),
                'must_change_password': 1 if must_change_password else 0,
                'failed_login_attempts': 0,
                'locked_until': None,
            }
            usable = {k: v for k, v in fields.items() if k in columns}
            names = ', '.join(usable)
            placeholders = ', '.join('?' for _ in usable)
            user_id = self.db.execute(
                f"INSERT INTO users ({names}) VALUES ({placeholders})",
                tuple(usable.values()))
            audit('user_create', actor_id=actor_id, actor_username=actor_username,
                  target_type='user', target_id=user_id,
                  details={'username': username, 'role_id': resolved_role_id})
            return {'success': True, 'message': 'ইউজার সফলভাবে তৈরি হয়েছে',
                    'id': user_id, 'user_id': user_id,
                    'user': self.get_user(user_id)}
        except Exception as e:
            logger.error(f"Failed to create user: {e}")
            return {'success': False, 'message': Messages.ERROR_SAVE}

    # Employee-worded alias.
    def create_employee(self, *args, **kwargs):
        return self.create_user(*args, **kwargs)

    # -- update -------------------------------------------------------------
    def update_user(self, user_id, data=None, actor_id=None,
                    actor_username=None, **kwargs):
        """ইউজার আপডেট করুন. Accepts a dict or kwargs (legacy UI passes dict)."""
        updates = {}
        if isinstance(data, dict):
            updates.update(data)
        updates.update(kwargs)
        try:
            existing = self.db.fetch_one(
                "SELECT * FROM users WHERE id = ?", (user_id,))
            if not existing:
                return {'success': False, 'message': 'ইউজার পাওয়া যায়নি'}
            if updates.get('email') and validate_email(updates['email']) is not True:
                return {'success': False, 'message': 'সঠিক ইমেইল দিন'}
            if 'username' in updates and updates['username'] != existing['username']:
                validation = validate_username(str(updates['username']).strip())
                if validation is not True:
                    return {'success': False, 'message': validation}
                clash = self.db.fetch_one(
                    "SELECT id FROM users WHERE username = ? AND id != ?",
                    (str(updates['username']).strip(), user_id))
                if clash:
                    return {'success': False, 'message': 'এই ইউজারনেম ইতিমধ্যে আছে'}

            fields = {}
            for field in ('username', 'full_name', 'email', 'phone', 'is_active'):
                if field in updates and updates[field] is not None:
                    fields[field] = updates[field]
            role_changed = False
            if 'role_id' in updates or 'role' in updates:
                resolved = self._resolve_role_id(updates.get('role_id'),
                                                  updates.get('role'))
                if resolved is None:
                    return {'success': False, 'message': 'রোল পাওয়া যায়নি'}
                fields['role_id'] = resolved
                role_changed = resolved != existing.get('role_id')
            if updates.get('password'):
                supplied = str(updates['password'])
                # Legacy UI pre-hashes; accept a bcrypt hash as-is.
                fields['password'] = (supplied if supplied.startswith(('$2b$', '$2a$'))
                                      else hash_password(supplied))
                fields['password_changed_at'] = None
                fields['must_change_password'] = 1
            if 'is_active' in fields:
                fields['is_active'] = 1 if fields['is_active'] else 0
                if not fields['is_active'] and self._is_last_active_admin(user_id):
                    return {'success': False,
                            'message': 'শেষ সক্রিয় Admin বন্ধ করা যাবে না'}
            if not fields:
                return {'success': False, 'message': 'কোন ফিল্ড আপডেট করার নেই'}
            fields['updated_at'] = get_current_datetime()
            update_user_fields(self.db, user_id, fields)
            if role_changed:
                audit('role_change', actor_id=actor_id,
                      actor_username=actor_username, target_type='user',
                      target_id=user_id,
                      details={'username': existing.get('username'),
                               'from_role_id': existing.get('role_id'),
                               'to_role_id': fields['role_id']})
            if fields.get('is_active') == 0:
                self._after_disable(user_id, existing, actor_id, actor_username)
            return {'success': True, 'message': Messages.SUCCESS_UPDATE,
                    'user': self.get_user(user_id)}
        except Exception as e:
            logger.error(f"Failed to update user: {e}")
            return {'success': False, 'message': Messages.ERROR_UPDATE}

    def _after_disable(self, user_id, existing, actor_id, actor_username):
        try:
            from auth.session import get_session_manager
            get_session_manager().invalidate_user_sessions(user_id)
        except Exception:
            pass
        audit('user_disable', actor_id=actor_id, actor_username=actor_username,
              target_type='user', target_id=user_id,
              details={'username': existing.get('username') if existing else None})

    def disable_user(self, user_id, actor_id=None, actor_username=None):
        """Disable an employee: login blocked, live sessions invalidated."""
        existing = self.db.fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
        if not existing:
            return {'success': False, 'message': 'ইউজার পাওয়া যায়নি'}
        if actor_id is not None and int(actor_id) == int(user_id):
            return {'success': False, 'message': 'নিজের অ্যাকাউন্ট বন্ধ করা যাবে না'}
        if self._is_last_active_admin(user_id):
            return {'success': False, 'message': 'শেষ সক্রিয় Admin বন্ধ করা যাবে না'}
        update_user_fields(self.db, user_id, {
            'is_active': 0, 'updated_at': get_current_datetime()})
        self._after_disable(user_id, existing, actor_id, actor_username)
        return {'success': True, 'message': 'কর্মচারী বন্ধ করা হয়েছে',
                'user': self.get_user(user_id)}

    def enable_user(self, user_id, actor_id=None, actor_username=None):
        existing = self.db.fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
        if not existing:
            return {'success': False, 'message': 'ইউজার পাওয়া যায়নি'}
        update_user_fields(self.db, user_id, {
            'is_active': 1, 'updated_at': get_current_datetime(),
            'failed_login_attempts': 0, 'locked_until': None})
        try:
            from auth.login import get_login_manager
            get_login_manager().clear_lockout(existing.get('username'))
        except Exception:
            pass
        audit('user_enable', actor_id=actor_id, actor_username=actor_username,
              target_type='user', target_id=user_id,
              details={'username': existing.get('username')})
        return {'success': True, 'message': 'কর্মচারী চালু করা হয়েছে',
                'user': self.get_user(user_id)}

    def delete_user(self, user_id, actor_id=None, actor_username=None):
        """ইউজার মুছে ফেলুন (soft delete == disable, history kept)."""
        result = self.disable_user(user_id, actor_id=actor_id,
                                   actor_username=actor_username)
        if result.get('success'):
            result['message'] = Messages.SUCCESS_DELETE
        return result

    def reset_password(self, user_id, new_password, actor_id=None,
                       actor_username=None):
        """Admin reset; employee must change it at next login."""
        from auth.password_manager import get_password_manager
        return get_password_manager().force_password_change(
            user_id, new_password, actor_id=actor_id,
            actor_username=actor_username)

    def unlock_user(self, user_id, actor_id=None, actor_username=None):
        """Clear failed-login lockout for an employee."""
        existing = self.db.fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
        if not existing:
            return {'success': False, 'message': 'ইউজার পাওয়া যায়নি'}
        update_user_fields(self.db, user_id, {
            'failed_login_attempts': 0, 'locked_until': None})
        try:
            from auth.login import get_login_manager
            get_login_manager().clear_lockout(existing.get('username'))
        except Exception:
            pass
        audit('user_unlock', actor_id=actor_id, actor_username=actor_username,
              target_type='user', target_id=user_id,
              details={'username': existing.get('username')})
        return {'success': True, 'message': 'লক খোলা হয়েছে'}

    def set_role(self, user_id, role, actor_id=None, actor_username=None):
        return self._role_manager().assign_role(
            user_id, role, actor_id=actor_id, actor_username=actor_username)

    # -- reads --------------------------------------------------------------
    def get_user(self, user_id):
        row = self.db.fetch_one(
            "SELECT u.*, r.name AS role_name FROM users u "
            "LEFT JOIN roles r ON u.role_id = r.id WHERE u.id = ?", (user_id,))
        return _public_user(row)

    def get_user_by_username(self, username):
        row = self.db.fetch_one(
            "SELECT u.*, r.name AS role_name FROM users u "
            "LEFT JOIN roles r ON u.role_id = r.id WHERE u.username = ?",
            (username,))
        return _public_user(row)

    def get_all_users(self, include_inactive=False):
        query = ("SELECT u.*, r.name AS role_name FROM users u "
                 "LEFT JOIN roles r ON u.role_id = r.id")
        if not include_inactive:
            query += " WHERE u.is_active = 1"
        query += " ORDER BY u.created_at DESC"
        return [_public_user(row) for row in self.db.fetch_all(query) or []]

    def search_users(self, keyword):
        term = f"%{keyword}%"
        rows = self.db.fetch_all(
            "SELECT u.*, r.name AS role_name FROM users u "
            "LEFT JOIN roles r ON u.role_id = r.id "
            "WHERE (u.username LIKE ? OR u.full_name LIKE ? OR u.email LIKE ?) "
            "AND u.is_active = 1 ORDER BY u.full_name",
            (term, term, term))
        return [_public_user(row) for row in rows or []]

    def get_user_stats(self, user_id):
        try:
            sales = self.db.fetch_one(
                "SELECT COUNT(*) AS count, SUM(total_amount) AS total "
                "FROM sales WHERE user_id = ?", (user_id,))
        except Exception:
            sales = None
        return {
            'total_sales': sales['count'] if sales else 0,
            'total_amount': (sales['total'] or 0) if sales else 0,
        }


_user_manager = None


def get_user_manager():
    global _user_manager
    if _user_manager is None:
        _user_manager = UserManager()
    return _user_manager


# Legacy module-level name; construction is lazy (no DB touched on import).
user_manager = UserManager()
