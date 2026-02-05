"""
SmartShop POS - Session Management
সেশন ম্যানেজমেন্ট এবং ইউজার ট্র্যাকিং
"""
import logging
import secrets
from datetime import datetime, timedelta
from typing import Dict, Optional, List
import threading

logger = logging.getLogger(__name__)


class Session:
    """একটি একক user session represent করে"""

    def __init__(self, user_id, username, full_name, role_id, session_timeout_minutes=30):
        """
        সেশন তৈরি করুন

        Args:
            user_id: ইউজার আইডি
            username: ইউজারনেম
            full_name: পূর্ণ নাম
            role_id: রোল আইডি
            session_timeout_minutes: টাইমআউট মিনিটে
        """
        self.session_id = secrets.token_urlsafe(32)
        self.user_id = user_id
        self.username = username
        self.full_name = full_name
        self.role_id = role_id
        self.created_at = datetime.now()
        self.last_activity = datetime.now()
        self.timeout_minutes = session_timeout_minutes
        self.is_active = True
        self.device_info = {}
        self.ip_address = None

    def update_activity(self):
        """সেশন activity আপডেট করুন"""
        self.last_activity = datetime.now()

    def is_expired(self) -> bool:
        """যাচাই করুন সেশন expired হয়েছে কিনা"""
        if not self.is_active:
            return True

        elapsed = datetime.now() - self.last_activity
        timeout = timedelta(minutes=self.timeout_minutes)
        return elapsed > timeout

    def get_info(self) -> Dict:
        """সেশন তথ্য পান"""
        return {
            'session_id': self.session_id,
            'user_id': self.user_id,
            'username': self.username,
            'full_name': self.full_name,
            'role_id': self.role_id,
            'created_at': self.created_at.isoformat(),
            'last_activity': self.last_activity.isoformat(),
            'is_active': self.is_active,
            'is_expired': self.is_expired(),
            'device_info': self.device_info,
            'ip_address': self.ip_address
        }


class SessionManager:
    """সকল user sessions manage করে"""

    def __init__(self, default_timeout_minutes=30):
        """
        SessionManager initialize করুন

        Args:
            default_timeout_minutes: ডিফল্ট টাইমআউট (মিনিটে)
        """
        self._sessions: Dict[str, Session] = {}
        self._user_sessions: Dict[int, List[str]] = {}  # user_id -> [session_ids]
        self._lock = threading.RLock()
        self.default_timeout_minutes = default_timeout_minutes

    def create_session(self, user_id, username, full_name, role_id) -> str:
        """
        নতুন সেশন তৈরি করুন

        Args:
            user_id: ইউজার আইডি
            username: ইউজারনেম
            full_name: পূর্ণ নাম
            role_id: রোল আইডি

        Returns:
            str: সেশন আইডি
        """
        with self._lock:
            session = Session(
                user_id, username, full_name, role_id,
                self.default_timeout_minutes
            )
            self._sessions[session.session_id] = session

            # ইউজার সেশন ট্র্যাক করুন
            if user_id not in self._user_sessions:
                self._user_sessions[user_id] = []
            self._user_sessions[user_id].append(session.session_id)

            logger.info(f"Session created for user: {username} (session_id: {session.session_id})")
            return session.session_id

    def get_session(self, session_id: str) -> Optional[Session]:
        """
        সেশন পান session ID দিয়ে

        Args:
            session_id: সেশন আইডি

        Returns:
            Session object অথবা None
        """
        with self._lock:
            session = self._sessions.get(session_id)

            if session is None:
                return None

            # সেশন expired হলে inactive করুন
            if session.is_expired():
                session.is_active = False
                logger.debug(f"Session expired: {session_id}")
                return None

            # Activity আপডেট করুন
            session.update_activity()
            return session

    def get_user_info(self, session_id: str) -> Optional[Dict]:
        """
        সেশন থেকে ইউজার তথ্য পান

        Args:
            session_id: সেশন আইডি

        Returns:
            ইউজার তথ্য dict অথবা None
        """
        session = self.get_session(session_id)
        if not session:
            return None

        return {
            'user_id': session.user_id,
            'username': session.username,
            'full_name': session.full_name,
            'role_id': session.role_id
        }

    def invalidate_session(self, session_id: str) -> bool:
        """
        সেশন invalidate করুন (logout)

        Args:
            session_id: সেশন আইডি

        Returns:
            bool: সফল হলে True
        """
        with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return False

            session.is_active = False
            user_id = session.user_id

            # ইউজার সেশন লিস্ট থেকে সরান
            if user_id in self._user_sessions:
                self._user_sessions[user_id].remove(session_id)

            logger.info(f"Session invalidated: {session_id}")
            return True

    def invalidate_user_sessions(self, user_id: int) -> int:
        """
        একজন ইউজারের সব সেশন invalidate করুন

        Args:
            user_id: ইউজার আইডি

        Returns:
            int: invalidate করা সেশনের সংখ্যা
        """
        with self._lock:
            session_ids = self._user_sessions.get(user_id, []).copy()
            count = 0

            for session_id in session_ids:
                if self.invalidate_session(session_id):
                    count += 1

            logger.info(f"Invalidated {count} sessions for user: {user_id}")
            return count

    def get_active_sessions(self, user_id: Optional[int] = None) -> List[Dict]:
        """
        Active sessions পান

        Args:
            user_id: specific ইউজারের জন্য (optional)

        Returns:
            List of session info dicts
        """
        with self._lock:
            active_sessions = []

            if user_id:
                # Specific ইউজারের সেশন
                session_ids = self._user_sessions.get(user_id, [])
            else:
                # সব সেশন
                session_ids = list(self._sessions.keys())

            for session_id in session_ids:
                session = self._sessions.get(session_id)
                if session and session.is_active and not session.is_expired():
                    active_sessions.append(session.get_info())

            return active_sessions

    def cleanup_expired_sessions(self) -> int:
        """
        Expired সেশন delete করুন

        Returns:
            int: delete করা সেশনের সংখ্যা
        """
        with self._lock:
            expired_session_ids = []

            for session_id, session in self._sessions.items():
                if session.is_expired():
                    expired_session_ids.append(session_id)

            count = 0
            for session_id in expired_session_ids:
                session = self._sessions.pop(session_id, None)
                if session:
                    user_id = session.user_id
                    if user_id in self._user_sessions:
                        self._user_sessions[user_id].remove(session_id)
                    count += 1

            if count > 0:
                logger.debug(f"Cleaned up {count} expired sessions")

            return count

    def update_device_info(self, session_id: str, device_info: Dict) -> bool:
        """
        সেশনের device info আপডেট করুন

        Args:
            session_id: সেশন আইডি
            device_info: ডিভাইস তথ্য

        Returns:
            bool: সফল হলে True
        """
        session = self.get_session(session_id)
        if not session:
            return False

        with self._lock:
            session.device_info = device_info
            return True

    def set_ip_address(self, session_id: str, ip_address: str) -> bool:
        """
        সেশনের IP address সেট করুন

        Args:
            session_id: সেশন আইডি
            ip_address: IP address

        Returns:
            bool: সফল হলে True
        """
        session = self.get_session(session_id)
        if not session:
            return False

        with self._lock:
            session.ip_address = ip_address
            return True

    def get_session_count(self, user_id: Optional[int] = None) -> int:
        """
        সেশন count পান

        Args:
            user_id: specific ইউজারের জন্য (optional)

        Returns:
            int: সেশন সংখ্যা
        """
        with self._lock:
            if user_id:
                return len(self._user_sessions.get(user_id, []))
            return len(self._sessions)

    def clear_all(self) -> None:
        """সব সেশন clear করুন (testing এর জন্য)"""
        with self._lock:
            self._sessions.clear()
            self._user_sessions.clear()
            logger.debug("All sessions cleared")


# Global session manager instance
_global_session_manager: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    """
    Global SessionManager পান

    Returns:
        SessionManager instance
    """
    global _global_session_manager
    if _global_session_manager is None:
        _global_session_manager = SessionManager()
    return _global_session_manager


def reset_session_manager() -> None:
    """SessionManager reset করুন (testing এর জন্য)"""
    global _global_session_manager
    if _global_session_manager is not None:
        _global_session_manager.clear_all()
    _global_session_manager = None
    logger.debug("Session manager reset")
