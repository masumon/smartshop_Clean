"""Authentication API (Step 4): real local login, session lock/unlock,
first-login password change, and permission-gated employee/role management.

Identity for protected routes: Authorization: Bearer <session_id>,
X-Session-Id header, or the Flask session set at login.  Employees who must
change their password, and locked sessions, are blocked from protected
routes (see auth.permission_middleware).
"""
from flask import Blueprint, jsonify, request, session

from auth.login import get_login_manager
from auth.permission_middleware import require_any_permission, require_permission
from auth.permissions import get_permission_manager
from auth.role import get_role_manager
from auth.session import get_session_manager
from auth.user import get_user_manager

auth_bp = Blueprint('auth', __name__)


def _body():
    return request.get_json(silent=True) or {}


def _session_id(data=None):
    auth = request.headers.get('Authorization', '')
    if auth.lower().startswith('bearer '):
        return auth[7:].strip()
    return (request.headers.get('X-Session-Id')
            or (data or {}).get('session_id')
            or session.get('session_id'))


def _actor():
    """(actor_id, actor_username) for the signed-in employee, if any."""
    session_id = _session_id()
    if session_id:
        auth_session = get_session_manager().peek_session(session_id)
        if auth_session:
            return auth_session.user_id, auth_session.username
    return session.get('user_id'), session.get('username')


@auth_bp.route('/login', methods=['POST'])
def api_login():
    data = _body()
    username = str(data.get('username') or '').strip()
    password = data.get('password') or ''
    if not username or not password:
        return jsonify({'success': False, 'message': 'ভুল ইউজারনেম বা পাসওয়ার্ড'}), 401
    result = get_login_manager().login(username, password)
    if not result.get('success'):
        if result.get('locked'):
            return jsonify({
                'success': False, 'message': result.get('message'),
                'error': 'account_locked', 'locked': True,
                'locked_until': result.get('locked_until'),
            }), 423
        # Generic message: do not reveal unknown vs disabled vs wrong password.
        return jsonify({'success': False, 'message': 'ভুল ইউজারনেম বা পাসওয়ার্ড'}), 401
    session['user_id'] = result['user']['id']
    session['username'] = result['user']['username']
    session['session_id'] = result['session_id']
    session['must_change_password'] = result['must_change_password']
    return jsonify(result), 200


@auth_bp.route('/logout', methods=['POST'])
def api_logout():
    result = get_login_manager().logout(_session_id(_body()))
    session.clear()
    return jsonify(result), 200


@auth_bp.route('/me', methods=['GET'])
def api_me():
    session_id = _session_id()
    if session_id:
        auth_session = get_session_manager().get_session(session_id)
        if auth_session is None:
            return jsonify({'success': False, 'error': 'unauthorized'}), 401
        if auth_session.is_locked:
            return jsonify({'success': False, 'error': 'session_locked'}), 423
        user_id = auth_session.user_id
    elif session.get('user_id'):
        user_id = session['user_id']
    else:
        return jsonify({'success': False, 'error': 'unauthorized'}), 401
    user = get_user_manager().get_user(user_id)
    if not user or not user.get('is_active'):
        return jsonify({'success': False, 'error': 'unauthorized'}), 401
    user['permissions'] = get_permission_manager().get_user_permissions(user_id)
    return jsonify({'success': True, 'user': user,
                    'must_change_password': user['must_change_password']}), 200


@auth_bp.route('/change-password', methods=['POST'])
def api_change_password():
    data = _body()
    session_id = _session_id(data)
    auth_session = (get_session_manager().get_session(session_id)
                    if session_id else None)
    if session_id and auth_session is None:
        return jsonify({'success': False, 'error': 'unauthorized'}), 401
    if auth_session is not None and auth_session.is_locked:
        return jsonify({'success': False, 'error': 'session_locked'}), 423
    user_id = (auth_session.user_id if auth_session
               else session.get('user_id'))
    if not user_id:
        return jsonify({'success': False, 'error': 'unauthorized'}), 401
    result = get_login_manager().change_password(
        data.get('old_password') or data.get('current_password') or '',
        data.get('new_password') or '',
        user_id=user_id)
    if not result.get('success'):
        return jsonify(result), 400
    session['must_change_password'] = False
    return jsonify(result), 200


@auth_bp.route('/lock', methods=['POST'])
def api_lock():
    session_id = _session_id(_body())
    if not session_id:
        return jsonify({'success': False, 'error': 'unauthorized'}), 401
    result = get_session_manager().lock_session(session_id)
    return jsonify(result), 200 if result.get('success') else 401


@auth_bp.route('/unlock', methods=['POST'])
def api_unlock():
    data = _body()
    session_id = _session_id(data)
    if not session_id:
        return jsonify({'success': False, 'error': 'unauthorized'}), 401
    result = get_session_manager().unlock_session(
        session_id, data.get('password') or '')
    if not result.get('success'):
        status = 423 if result.get('account_locked') else 401
        return jsonify(result), status
    return jsonify(result), 200


# -- employee management (permission-gated) ----------------------------------
@auth_bp.route('/users', methods=['GET'])
@require_any_permission('list_users', 'read_user', 'manage_users')
def api_list_users():
    include_inactive = request.args.get('include_inactive') in ('1', 'true')
    users = get_user_manager().get_all_users(include_inactive=include_inactive)
    return jsonify({'success': True, 'users': users}), 200


@auth_bp.route('/users', methods=['POST'])
@require_any_permission('create_user', 'manage_users')
def api_create_user():
    data = _body()
    actor_id, actor_username = _actor()
    result = get_user_manager().create_user(
        username=data.get('username') or '',
        password=data.get('password') or '',
        full_name=data.get('full_name') or '',
        email=data.get('email'),
        phone=data.get('phone'),
        role_id=data.get('role_id'),
        role=data.get('role') or data.get('role_name'),
        actor_id=actor_id, actor_username=actor_username)
    return jsonify(result), 201 if result.get('success') else 400


@auth_bp.route('/users/<int:user_id>/disable', methods=['POST'])
@require_any_permission('update_user', 'manage_users')
def api_disable_user(user_id):
    actor_id, actor_username = _actor()
    result = get_user_manager().disable_user(
        user_id, actor_id=actor_id, actor_username=actor_username)
    return jsonify(result), 200 if result.get('success') else 400


@auth_bp.route('/users/<int:user_id>/enable', methods=['POST'])
@require_any_permission('update_user', 'manage_users')
def api_enable_user(user_id):
    actor_id, actor_username = _actor()
    result = get_user_manager().enable_user(
        user_id, actor_id=actor_id, actor_username=actor_username)
    return jsonify(result), 200 if result.get('success') else 400


@auth_bp.route('/users/<int:user_id>/reset-password', methods=['POST'])
@require_any_permission('update_user', 'manage_users')
def api_reset_password(user_id):
    actor_id, actor_username = _actor()
    result = get_user_manager().reset_password(
        user_id, _body().get('new_password') or _body().get('password') or '',
        actor_id=actor_id, actor_username=actor_username)
    return jsonify(result), 200 if result.get('success') else 400


@auth_bp.route('/users/<int:user_id>/role', methods=['POST'])
@require_any_permission('update_user', 'manage_users', 'manage_roles')
def api_set_user_role(user_id):
    data = _body()
    actor_id, actor_username = _actor()
    result = get_user_manager().set_role(
        user_id, data.get('role_id') or data.get('role') or data.get('role_name'),
        actor_id=actor_id, actor_username=actor_username)
    return jsonify(result), 200 if result.get('success') else 400


# -- role management (permission-gated) --------------------------------------
@auth_bp.route('/roles', methods=['GET'])
@require_any_permission('view_roles', 'manage_roles', 'list_users')
def api_list_roles():
    return jsonify({'success': True,
                    'roles': get_role_manager().get_all_roles()}), 200


@auth_bp.route('/roles', methods=['POST'])
@require_permission('manage_roles')
def api_create_role():
    data = _body()
    actor_id, actor_username = _actor()
    result = get_role_manager().create_role(
        data.get('name') or '', description=data.get('description') or '',
        permissions=data.get('permissions') or [],
        actor_id=actor_id, actor_username=actor_username)
    return jsonify(result), 201 if result.get('success') else 400


@auth_bp.route('/roles/<int:role_id>', methods=['PUT', 'PATCH'])
@require_permission('manage_roles')
def api_update_role(role_id):
    data = _body()
    actor_id, actor_username = _actor()
    result = get_role_manager().update_role(
        role_id, description=data.get('description'),
        permissions=data.get('permissions'), name=data.get('name'),
        actor_id=actor_id, actor_username=actor_username)
    return jsonify(result), 200 if result.get('success') else 400


@auth_bp.route('/roles/<int:role_id>', methods=['DELETE'])
@require_permission('manage_roles')
def api_delete_role(role_id):
    actor_id, actor_username = _actor()
    result = get_role_manager().delete_role(
        role_id, actor_id=actor_id, actor_username=actor_username)
    return jsonify(result), 200 if result.get('success') else 400
