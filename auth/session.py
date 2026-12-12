"""
SmartShop POS - Session Management (Step 4)

In-memory sessions with inactivity timeout plus lock/unlock: locking keeps
the session (and its identity) but blocks use until the same employee
re-enters their password, verified through the login manager.  A locked
session still expires on the normal inactivity timeout.
"""
import logging
import secrets
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from auth._common import audit, env_int

logger = logging.getLogger(__name__)


def _default_timeout_minutes():
    return env_int(('SESSION_TIMEOUT_MINUTES', 'SMARTSHOP_SESSION_TIMEOUT_MINUTES'), 30)


class Session:
    """একটি একক user session represent করে"""

    def __init__(self, user_id, username, full_name, role_id,
                 session_timeout_minutes=30, role_name=None,
                 must_change_password=False, timeout_seconds=None):
        self.session_id = secrets.token_urlsafe(32)
        self.user_id = user_id
        self.username = username
        self.full_name = full_name
        self.role_id = role_id
        self.role_name = role_name
        self.must_change_password = bool(must_change_password)
        self.created_at = datetime.now()
        self.last_activity = datetime.now()
        self.timeout_minutes = session_timeout_minutes
        self.timeout_seconds = timeout_seconds
        self.is_active = True
        self.is_locked = False
        self.locked_at = None
        self.device_info = {}
        self.ip_address = None

    @property
    def timeout(self) -> timedelta:
        if self.timeout_seconds is not None:
            return timedelta(seconds=self.timeout_seconds)
        return timedelta(minutes=self.timeout_minutes)

    def update_activity(self):
        """সেশন activity আপডেট করুন (locked sessions do not refresh)."""
        if not self.is_locked:
            self.last_activity = datetime.now()

    def touch(self):
        self.update_activity()

    def is_expired(self) -> bool:
        if not self.is_active:
            return True
        return (datetime.now() - self.last_activity) > self.timeout

    def lock(self):
        self.is_locked = True
        self.locked_at = datetime.now()

    def unlock(self):
        self.is_locked = False
        self.locked_at = None
        self.last_activity = datetime.now()

    def get_info(self) -> Dict:
        return {
            'session_id': self.session_id,
            'user_id': self.user_id,
            'username': self.username,
            'full_name': self.full_name,
            'role_id': self.role_id,
            'role_name': self.role_name,
            'must_change_password': self.must_change_password,
            'created_at': self.created_at.isoformat(),
            'last_activity': self.last_activity.isoformat(),
            'is_active': self.is_active,
            'is_locked': self.is_locked,
            'locked_at': self.locked_at.isoformat() if self.locked_at else None,
            'is_expired': self.is_expired(),
            'device_info': self.device_info,
            'ip_address': self.ip_address,
        }


class SessionManager:
    """সকল user sessions manage করে"""

    def __init__(self, default_timeout_minutes=None, default_timeout_seconds=None):
        self._sessions: Dict[str, Session] = {}
        self._user_sessions: Dict[int, List[str]] = {}
        self._lock = threading.RLock()
        self.default_timeout_minutes = (
            _default_timeout_minutes() if default_timeout_minutes is None
            else default_timeout_minutes)
        self.default_timeout_seconds = default_timeout_seconds

    def create_session(self, user_id, username, full_name, role_id,
                       role_name=None, must_change_password=False,
                       timeout_minutes=None, timeout_seconds=None) -> str:
        with self._lock:
            session = Session(
                user_id, username, full_name, role_id,
                self.default_timeout_minutes if timeout_minutes is None
                else timeout_minutes,
                role_name=role_name,
                must_change_password=must_change_password,
                timeout_seconds=(self.default_timeout_seconds
                                 if timeout_seconds is None else timeout_seconds),
            )
            self._sessions[session.session_id] = session
            self._user_sessions.setdefault(user_id, []).append(session.session_id)
            logger.info(f"Session created for user: {username}")
            return session.session_id

    def _lookup(self, session_id) -> Optional[Session]:
        """Raw lookup; expired sessions are invalidated and reported missing."""
        if not session_id:
            return None
        session = self._sessions.get(session_id)
        if session is None:
            return None
        if session.is_expired():
            session.is_active = False
            logger.debug("Session expired")
            return None
        return session

    def get_session(self, session_id: str, touch: bool = True) -> Optional[Session]:
        """সেশন পান. Locked sessions are returned (check is_locked) but their
        activity clock is not refreshed, so the timeout still applies."""
        with self._lock:
            session = self._lookup(session_id)
            if session is None:
                return None
            if touch:
                session.update_activity()
            return session

    def peek_session(self, session_id: str) -> Optional[Session]:
        return self.get_session(session_id, touch=False)

    def is_locked(self, session_id: str) -> bool:
        with self._lock:
            session = self._lookup(session_id)
            return bool(session and session.is_locked)

    def get_user_info(self, session_id: str) -> Optional[Dict]:
        """ইউজার তথ্য; None when missing/expired/locked."""
        session = self.get_session(session_id)
        if not session or session.is_locked:
            return None
        return {
            'user_id': session.user_id,
            'id': session.user_id,
            'username': session.username,
            'full_name': session.full_name,
            'role_id': session.role_id,
            'role_name': session.role_name,
            'must_change_password': session.must_change_password,
        }

    # -- lock / unlock ------------------------------------------------------
    def lock_session(self, session_id: str, actor_id=None,
                     actor_username=None) -> Dict:
        with self._lock:
            session = self._lookup(session_id)
            if session is None:
                return {'success': False, 'message': 'সেশন পাওয়া যায়নি বা মেয়াদ শেষ'}
            session.lock()
            audit('session_lock', actor_id=actor_id or session.user_id,
                  actor_username=actor_username or session.username,
                  target_type='session', target_id=session.user_id,
                  details={'username': session.username})
            return {'success': True, 'locked': True,
                    'message': 'সেশন লক হয়েছে'}

    def unlock_session(self, session_id: str, password, verifier=None) -> Dict:
        """Unlock only after the session owner's password verifies.

        verifier(username, password) may return bool or a login-style dict;
        by default the login manager verifies (lockout/disable rules apply).
        """
        with self._lock:
            session = self._lookup(session_id)
            if session is None:
                return {'success': False, 'message': 'সেশন পাওয়া যায়নি বা মেয়াদ শেষ'}
            if not session.is_locked:
                return {'success': True, 'locked': False,
                        'message': 'সেশন লক ছিল না'}
            username = session.username
        # Verify outside the session lock (bcrypt is slow).
        verified = False
        failure = {}
        try:
            if verifier is not None:
                result = verifier(username, password)
            else:
                from auth.login import get_login_manager
                result = get_login_manager().verify_credentials(username, password)
            if isinstance(result, dict):
                verified = bool(result.get('success'))
                failure = result
                result_user = result.get('user') or {}
                if verified and result_user.get('username') not in (None, username):
                    verified = False
            else:
                verified = bool(result)
        except Exception as e:
            logger.error(f"Unlock verification error: {e}")
            verified = False
        with self._lock:
            session = self._lookup(session_id)
            if session is None:
                return {'success': False, 'message': 'সেশন পাওয়া যায়নি বা মেয়াদ শেষ'}
            if not verified:
                audit('session_unlock_failed', actor_id=session.user_id,
                      actor_username=session.username,
                      target_type='session', target_id=session.user_id,
                      details={'username': session.username})
                response = {'success': False, 'locked': True,
                            'message': 'ভুল পাসওয়ার্ড'}
                if failure.get('locked'):
                    response['account_locked'] = True
                    response['locked_until'] = failure.get('locked_until')
                return response
            session.unlock()
            audit('session_unlock', actor_id=session.user_id,
                  actor_username=session.username,
                  target_type='session', target_id=session.user_id,
                  details={'username': session.username})
            return {'success': True, 'locked': False,
                    'message': 'সেশন আনলক হয়েছে'}

    # -- invalidation -------------------------------------------------------
    def invalidate_session(self, session_id: str) -> bool:
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return False
            session.is_active = False
            session.is_locked = False
            ids = self._user_sessions.get(session.user_id, [])
            if session_id in ids:
                ids.remove(session_id)
            logger.info("Session invalidated")
            return True

    def invalidate_user_sessions(self, user_id: int) -> int:
        with self._lock:
            count = 0
            for session_id in list(self._user_sessions.get(user_id, [])):
                if self.invalidate_session(session_id):
                    count += 1
            logger.info(f"Invalidated {count} sessions for user: {user_id}")
            return count

    def get_active_sessions(self, user_id: Optional[int] = None) -> List[Dict]:
        with self._lock:
            if user_id:
                session_ids = list(self._user_sessions.get(user_id, []))
            else:
                session_ids = list(self._sessions.keys())
            active = []
            for session_id in session_ids:
                session = self._sessions.get(session_id)
                if session and session.is_active and not session.is_expired():
                    active.append(session.get_info())
            return active

    def cleanup_expired_sessions(self) -> int:
        with self._lock:
            count = 0
            for session_id, session in list(self._sessions.items()):
                if session.is_expired():
                    self._sessions.pop(session_id, None)
                    ids = self._user_sessions.get(session.user_id, [])
                    if session_id in ids:
                        ids.remove(session_id)
                    count += 1
            if count:
                logger.debug(f"Cleaned up {count} expired sessions")
            return count

    def update_device_info(self, session_id: str, device_info: Dict) -> bool:
        session = self.get_session(session_id)
        if not session:
            return False
        with self._lock:
            session.device_info = device_info
            return True

    def set_ip_address(self, session_id: str, ip_address: str) -> bool:
        session = self.get_session(session_id)
        if not session:
            return False
        with self._lock:
            session.ip_address = ip_address
            return True

    def set_must_change_password(self, session_id: str, value: bool) -> bool:
        with self._lock:
            session = self._lookup(session_id)
            if session is None:
                return False
            session.must_change_password = bool(value)
            return True

    def get_session_count(self, user_id: Optional[int] = None) -> int:
        with self._lock:
            if user_id:
                return len(self._user_sessions.get(user_id, []))
            return len(self._sessions)

    def clear_all(self) -> None:
        with self._lock:
            self._sessions.clear()
            self._user_sessions.clear()
            logger.debug("All sessions cleared")


_global_session_manager: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    global _global_session_manager
    if _global_session_manager is None:
        _global_session_manager = SessionManager()
    return _global_session_manager


def reset_session_manager() -> None:
    global _global_session_manager
    if _global_session_manager is not None:
        _global_session_manager.clear_all()
    _global_session_manager = None
    logger.debug("Session manager reset")
