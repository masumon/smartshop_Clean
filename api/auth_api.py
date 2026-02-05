"""Authentication API"""
from flask import Blueprint, request, jsonify
from auth.login import get_login_manager

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['POST'])
def api_login():
    data = request.json
    result = get_login_manager().login(data.get('username'), data.get('password'))
    return jsonify(result)
