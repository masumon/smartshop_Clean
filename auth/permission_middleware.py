"""
SmartShop POS - Permission Middleware (Step 4)

Identity comes from the Flask session (user_id / session_id) or from an
Authorization: Bearer <session_id> / X-Session-Id header carrying an
auth.session session.  Locked sessions and employees who must still change
their first-login password are blocked from everything except the
change-password permission.  Disabled employees fail permission checks.
"""
import logging
from functools import wraps

from flask import jsonify, request, session

from auth.permissions import canonical_permission, get_permission_manager

logger = logging.getLogger(__name__)


def _request_session_id():
    auth = request.headers.get('Authorization', '')
    if auth.lower().startswith('bearer '):
        return auth[7:].strip()
    return (request.headers.get('X-Session-Id')
            or session.get('session_id'))


def resolve_current_user():
    """Return (user_id, error_response_or_None, must_change_password)."""
    session_id = _request_session_id()
    if session_id:
        from auth.session import get_session_manager
        auth_session = get_session_manager().get_session(session_id)
        if auth_session is None:
            return None, (jsonify({
                'success': False, 'message': 'Session expired',
                'error': 'unauthorized'}), 401), False
        if auth_session.is_locked:
            return None, (jsonify({
                'success': False, 'message': 'Session locked',
                'error': 'session_locked'}), 423), False
        return auth_session.user_id, None, bool(auth_session.must_change_password)
    user_id = session.get('user_id')
    if user_id:
        return user_id, None, bool(session.get('must_change_password'))
    return None, (jsonify({
        'success': False, 'message': 'Authentication required',
        'error': 'unauthorized'}), 401), False


def current_user_id():
    user_id, error, _must_change = resolve_current_user()
    return None if error else user_id


def _check(permissions, mode):
    user_id, error, must_change = resolve_current_user()
    if error:
        logger.warning(f"Unauthorized access attempt to {request.path}")
        return error
    canonical = [canonical_permission(p) for p in permissions]
    if must_change and canonical != ['change_password']:
        return jsonify({
            'success': False,
            'message': 'Password change required',
            'error': 'password_change_required',
            'must_change_password': True,
        }), 403
    manager = get_permission_manager()
    checks = [manager.user_has_permission(user_id, p) for p in canonical]
    allowed = all(checks) if mode == 'all' else any(checks)
    if not allowed:
        logger.warning(f"Permission denied for user {user_id}: {canonical}")
        return jsonify({
            'success': False,
            'message': 'Permission denied',
            'error': 'forbidden',
        }), 403
    return None


def require_permission(permission: str):
    """Decorator: the signed-in employee must hold this permission."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            error = _check([permission], 'all')
            if error:
                return error
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def require_any_permission(*permissions: str):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            error = _check(list(permissions), 'any')
            if error:
                return error
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def require_all_permissions(*permissions: str):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            error = _check(list(permissions), 'all')
            if error:
                return error
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def require_role(*role_names: str):
    """Decorator: the signed-in employee's role must be one of role_names."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            user_id, error, must_change = resolve_current_user()
            if error:
                return error
            if must_change:
                return jsonify({
                    'success': False, 'message': 'Password change required',
                    'error': 'password_change_required',
                    'must_change_password': True}), 403
            role_name = get_permission_manager().get_user_role_name(user_id)
            if role_name not in role_names:
                return jsonify({
                    'success': False, 'message': 'Permission denied',
                    'error': 'forbidden'}), 403
            return f(*args, **kwargs)
        return decorated_function
    return decorator
