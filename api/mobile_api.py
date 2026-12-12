"""
SmartShop POS - Mobile API Endpoints (Step 1 honest behaviour)

Login is checked against the real local user database. Every other
route returns connection_pending until authenticated mobile API is
built in the real-API step; no client-supplied user_id is trusted and
no offline sale is claimed saved when it was not stored.
"""
import logging
from flask import Blueprint, jsonify, request
from auth.login import get_login_manager
import settings

logger = logging.getLogger(__name__)
mobile_bp = Blueprint('mobile', __name__, url_prefix='/api/v1/mobile')

def _pending(feature):
    return jsonify({
        'success': False,
        'status': 'connection_pending',
        'message': f'সংযোগ বাকি / Connection pending: {feature} API is not connected yet',
    }), 501


@mobile_bp.route('/auth/login', methods=['POST'])
def mobile_login():
    data = request.get_json(silent=True) or {}
    username = str(data.get('username') or '').strip()
    password = str(data.get('password') or '')
    if not username or not password:
        return jsonify({'success': False, 'message': 'ভুল ইউজারনেম বা পাসওয়ার্ড'}), 401
    result = get_login_manager().login(username, password)
    if not result.get('success'):
        return jsonify({'success': False, 'message': 'ভুল ইউজারনেম বা পাসওয়ার্ড'}), 401
    return jsonify({
        'success': True,
        'user': result['user'],
        'session_id': result['session_id'],
        'app_version': settings.APP_VERSION,
    }), 200

@mobile_bp.route('/auth/logout', methods=['POST'])
def mobile_logout():
    return _pending('Mobile logout')

@mobile_bp.route('/products/search', methods=['GET'])
def search_products():
    return _pending('Mobile product search')

@mobile_bp.route('/products/by-barcode/<barcode>', methods=['GET'])
def get_product_by_barcode(barcode):
    return _pending('Mobile product lookup')

@mobile_bp.route('/customers/by-phone/<phone>', methods=['GET'])
def get_customer_by_phone(phone):
    return _pending('Mobile customer lookup')

@mobile_bp.route('/sales/create', methods=['POST'])
def create_mobile_sale():
    return _pending('Mobile sale creation')

@mobile_bp.route('/sales/offline', methods=['POST'])
def create_offline_sale():
    return _pending('Offline sale sync')

@mobile_bp.route('/sync/data', methods=['POST'])
def sync_offline_data():
    return _pending('Mobile sync')

@mobile_bp.route('/app/config', methods=['GET'])
def get_app_config():
    return _pending('Mobile app config')

@mobile_bp.route('/app/version', methods=['GET'])
def check_app_version():
    return jsonify({
        'success': True,
        'current_version': settings.APP_VERSION,
        'update_available': False,
    }), 200
