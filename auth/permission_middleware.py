"""
SmartShop POS - Permission Middleware
পারমিশন-বেসড access control
"""
import logging
from functools import wraps
from flask import request, session, jsonify
from auth.permissions import get_permission_manager

logger = logging.getLogger(__name__)


def require_permission(permission: str):
    """
    Permission requirement decorator

    Usage:
        @app.route('/api/sales', methods=['POST'])
        @require_permission('create_sale')
        def create_sale():
            return jsonify({'status': 'ok'})
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Session থেকে user_id পান
            user_id = session.get('user_id')

            if not user_id:
                logger.warning(f"Unauthorized access attempt to {request.path}")
                return jsonify({
                    'success': False,
                    'message': 'Authentication required',
                    'error': 'unauthorized'
                }), 401

            # Permission check করুন
            permission_manager = get_permission_manager()
            has_permission = permission_manager.user_has_permission(user_id, permission)

            if not has_permission:
                logger.warning(f"Permission denied for user {user_id}: {permission}")
                return jsonify({
                    'success': False,
                    'message': f'Permission denied: {permission}',
                    'error': 'forbidden'
                }), 403

            return f(*args, **kwargs)

        return decorated_function
    return decorator


def require_any_permission(*permissions: str):
    """
    Multiple permissions এর মধ্যে যেকোনো একটি থাকলে allow করুন

    Usage:
        @require_any_permission('update_sale', 'delete_sale')
        def modify_sale():
            pass
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            user_id = session.get('user_id')

            if not user_id:
                return jsonify({
                    'success': False,
                    'message': 'Authentication required',
                    'error': 'unauthorized'
                }), 401

            permission_manager = get_permission_manager()
            has_any = any(
                permission_manager.user_has_permission(user_id, perm)
                for perm in permissions
            )

            if not has_any:
                logger.warning(f"Permission denied for user {user_id}: {permissions}")
                return jsonify({
                    'success': False,
                    'message': f'Permission denied',
                    'error': 'forbidden'
                }), 403

            return f(*args, **kwargs)

        return decorated_function
    return decorator


def require_all_permissions(*permissions: str):
    """
    সব permissions থাকা দরকার

    Usage:
        @require_all_permissions('read_report', 'export_report')
        def export_report():
            pass
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            user_id = session.get('user_id')

            if not user_id:
                return jsonify({
                    'success': False,
                    'message': 'Authentication required',
                    'error': 'unauthorized'
                }), 401

            permission_manager = get_permission_manager()
            has_all = all(
                permission_manager.user_has_permission(user_id, perm)
                for perm in permissions
            )

            if not has_all:
                logger.warning(f"Permission denied for user {user_id}: {permissions}")
                return jsonify({
                    'success': False,
                    'message': f'Permission denied',
                    'error': 'forbidden'
                }), 403

            return f(*args, **kwargs)

        return decorated_function
    return decorator
