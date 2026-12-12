#!/usr/bin/env python3
"""
SmartShop POS - cloud entry point (honest Step 1 behaviour).

No demo data and no demo login. Until the separate POS online
database/API is connected (later step), data endpoints return an
explicit 501 "connection pending" response instead of fake numbers.
Login is checked against the real local user database only.
ABO Enterprise is not touched by this module.
"""
import logging
import os
import sys

from flask import Flask, jsonify, request
from flask_cors import CORS

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import settings  # noqa: E402  (fails closed in production without secrets)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
)
logger = logging.getLogger(__name__)

template_folder = os.path.join(os.path.dirname(__file__), 'web_dashboard', 'frontend')
app = Flask(__name__, template_folder=template_folder, static_folder=template_folder)
app.config['DEBUG'] = False
app.config['PROPAGATE_EXCEPTIONS'] = False
app.config['SECRET_KEY'] = settings.API_SECRET_KEY

# CORS is restricted to configured origins only (never allow-all).
CORS(app, origins=settings.API_CORS_ORIGINS)


def _pending(feature):
    """Honest pending response: feature stays, connection is not ready."""
    return jsonify({
        'success': False,
        'status': 'connection_pending',
        'message': f'সংযোগ বাকি / Connection pending: {feature} is not connected yet',
    }), 501


@app.route('/health', methods=['GET'])
def health_check():
    return jsonify({
        'status': 'ok',
        'service': 'SmartShop POS',
        'version': settings.APP_VERSION,
        'environment': settings.ENVIRONMENT,
    }), 200


@app.route('/api/info', methods=['GET'])
def api_info():
    return jsonify({
        'name': 'SmartShop POS',
        'version': settings.APP_VERSION,
        'status': 'connection_pending',
        'message': 'সংযোগ বাকি / Connection pending: online POS database/API is not connected yet',
        'features': {
            'sales': 'connection_pending',
            'customers': 'connection_pending',
            'products': 'connection_pending',
            'inventory': 'connection_pending',
            'analytics': 'connection_pending',
            'mobile_api': 'connection_pending',
            'cloud_sync': 'connection_pending',
        },
    }), 200


@app.route('/', methods=['GET'])
def index():
    return (
        '<!DOCTYPE html><html lang="bn"><head><meta charset="utf-8">'
        '<title>SmartShop POS</title></head><body>'
        '<h1>SmartShop POS</h1>'
        '<p>সংযোগ বাকি / Connection pending: অনলাইন ড্যাশবোর্ড এখনো যুক্ত হয়নি। '
        'কোনো নকল তথ্য দেখানো হচ্ছে না।</p>'
        '</body></html>'
    ), 200


@app.route('/api/login', methods=['POST'])
def login():
    """Real authentication only. Wrong credentials always fail."""
    data = request.get_json(silent=True) or {}
    username = str(data.get('username') or '').strip()
    password = str(data.get('password') or '')
    if not username or not password:
        return jsonify({
            'success': False,
            'message': 'ভুল ইউজারনেম বা পাসওয়ার্ড / Invalid credentials',
        }), 401
    try:
        from auth.login import get_login_manager
        result = get_login_manager().login(username, password)
    except Exception:
        logger.exception('Login backend unavailable')
        return jsonify({
            'success': False,
            'status': 'connection_pending',
            'message': 'সংযোগ বাকি / Connection pending: login service is not available',
        }), 503
    if not result.get('success'):
        return jsonify({
            'success': False,
            'message': 'ভুল ইউজারনেম বা পাসওয়ার্ড / Invalid credentials',
        }), 401
    return jsonify({
        'success': True,
        'message': 'Login successful',
        'user': result.get('user'),
        'session_id': result.get('session_id'),
    }), 200


# Data endpoints stay present (features are not deleted) but honestly
# report pending until the separate POS online database/API exists.
@app.route('/api/dashboard', methods=['GET'])
def dashboard_data():
    return _pending('Dashboard data')


@app.route('/api/products', methods=['GET'])
def get_products():
    return _pending('Products')


@app.route('/api/products/<product_id>', methods=['GET'])
def get_product(product_id):
    return _pending('Products')


@app.route('/api/customers', methods=['GET'])
def get_customers():
    return _pending('Customers')


@app.route('/api/customers/<customer_id>', methods=['GET'])
def get_customer(customer_id):
    return _pending('Customers')


@app.route('/api/sales', methods=['GET'])
def get_sales():
    return _pending('Sales')


@app.route('/api/sales/<sale_id>', methods=['GET'])
def get_sale(sale_id):
    return _pending('Sales')


@app.route('/api/analytics/summary', methods=['GET'])
def analytics_summary():
    return _pending('Analytics')


@app.route('/api/reports/sales', methods=['GET'])
def sales_report():
    return _pending('Sales report')


@app.route('/api/reports/inventory', methods=['GET'])
def inventory_report():
    return _pending('Inventory report')


@app.route('/api/v1/mobile/app/config', methods=['GET'])
def mobile_config():
    return jsonify({
        'success': False,
        'status': 'connection_pending',
        'message': 'সংযোগ বাকি / Connection pending: mobile API is not connected yet',
        'config': {
            'version': settings.APP_VERSION,
            'appName': 'SmartShop POS',
            'features': {
                'offline': False,
                'sync': False,
                'reporting': False,
                'payments': False,
            },
        },
    }), 501


@app.route('/api/v1/mobile/app/version', methods=['GET'])
def mobile_version():
    return jsonify({
        'success': True,
        'version': settings.APP_VERSION,
        'latestVersion': settings.APP_VERSION,
        'updateRequired': False,
    }), 200


@app.route('/api/v1/mobile/products/search', methods=['GET', 'POST'])
def mobile_product_search():
    return _pending('Mobile product search')


@app.route('/api/payment/methods', methods=['GET'])
def payment_methods():
    return jsonify({
        'success': True,
        'methods': [
            {'id': 'cash', 'name': 'Cash', 'enabled': True},
            {'id': 'bkash', 'name': 'bKash', 'enabled': False, 'status': 'connection_pending'},
            {'id': 'nagad', 'name': 'Nagad', 'enabled': False, 'status': 'connection_pending'},
            {'id': 'rocket', 'name': 'Rocket', 'enabled': False, 'status': 'connection_pending'},
            {'id': 'stripe', 'name': 'Stripe', 'enabled': False, 'status': 'connection_pending'},
        ],
    }), 200


@app.route('/api/docs', methods=['GET'])
def api_docs():
    return jsonify({
        'api_version': 'v1',
        'service': 'SmartShop POS',
        'version': settings.APP_VERSION,
        'status': 'connection_pending',
        'message': 'Data endpoints return 501 until the separate POS online database/API is connected.',
        'endpoints': {
            'auth': ['POST /api/login'],
            'products': ['GET /api/products', 'GET /api/products/<id>'],
            'customers': ['GET /api/customers', 'GET /api/customers/<id>'],
            'sales': ['GET /api/sales', 'GET /api/sales/<id>'],
            'analytics': ['GET /api/analytics/summary'],
            'reports': ['GET /api/reports/sales', 'GET /api/reports/inventory'],
            'mobile': ['GET /api/v1/mobile/app/config', 'GET /api/v1/mobile/app/version'],
            'payment': ['GET /api/payment/methods'],
            'dashboard': ['GET /api/dashboard'],
        },
    }), 200


@app.errorhandler(404)
def not_found(error):
    return jsonify({'success': False, 'error': 'Not Found',
                    'message': 'The requested resource was not found'}), 404


@app.errorhandler(500)
def server_error(error):
    logger.error('Internal server error')
    return jsonify({'success': False, 'error': 'Internal Server Error',
                    'message': 'An internal server error occurred'}), 500


def main():
    port = int(os.getenv('PORT', 8080))
    host = os.getenv('HOST', '0.0.0.0')
    logger.info('SmartShop POS cloud entry starting on %s:%s', host, port)
    app.run(host=host, port=port, debug=False, use_reloader=False)


if __name__ == '__main__':
    main()
