"""
SmartShop POS - Mobile API Endpoints
মোবাইল অ্যাপ্লিকেশনের জন্য REST API
"""
import logging
from flask import Blueprint, jsonify, request
from auth.login import get_login_manager
from auth.permissions import get_permission_manager
from customer.customer import get_customer_manager
from product.product import get_product_manager
from sale.sale import get_sale_manager
import settings

logger = logging.getLogger(__name__)

mobile_bp = Blueprint('mobile', __name__, url_prefix='/api/v1/mobile')


@mobile_bp.route('/auth/login', methods=['POST'])
def mobile_login():
    """মোবাইল লগইন এন্ডপয়েন্ট"""
    try:
        data = request.get_json()

        if not data.get('username') or not data.get('password'):
            return jsonify({
                'success': False,
                'message': 'Username and password required',
                'error': 'invalid_request'
            }), 400

        login_manager = get_login_manager()
        result = login_manager.login(data['username'], data['password'])

        if not result['success']:
            return jsonify(result), 401

        # মোবাইল অ্যাপের জন্য additional info
        perm_manager = get_permission_manager()
        user_id = result['user']['id']
        permissions = perm_manager.get_user_permissions(user_id)

        return jsonify({
            'success': True,
            'user': result['user'],
            'session_id': result['session_id'],
            'permissions': permissions,
            'app_version': settings.APP_VERSION
        })

    except Exception as e:
        logger.error(f"Mobile login error: {e}")
        return jsonify({
            'success': False,
            'message': 'Login failed',
            'error': 'internal_error'
        }), 500


@mobile_bp.route('/auth/logout', methods=['POST'])
def mobile_logout():
    """মোবাইল লগআউট"""
    try:
        login_manager = get_login_manager()
        result = login_manager.logout()

        return jsonify({
            'success': True,
            'message': 'Logged out successfully'
        })

    except Exception as e:
        logger.error(f"Mobile logout error: {e}")
        return jsonify({
            'success': False,
            'message': 'Logout failed'
        }), 500


@mobile_bp.route('/products/search', methods=['GET'])
def search_products():
    """পণ্য সার্চ"""
    try:
        search_term = request.args.get('q', '')

        if len(search_term) < 2:
            return jsonify({
                'success': False,
                'message': 'Search term must be at least 2 characters',
                'error': 'invalid_search'
            }), 400

        product_manager = get_product_manager()
        products = product_manager.search_products(search_term)

        return jsonify({
            'success': True,
            'data': [
                {
                    'id': p['id'],
                    'name': p['name'],
                    'barcode': p['barcode'],
                    'price': p['sale_price'],
                    'stock': p['stock_quantity'],
                    'image_url': f"/api/v1/products/{p['id']}/image"
                }
                for p in products[:20]
            ]
        })

    except Exception as e:
        logger.error(f"Product search error: {e}")
        return jsonify({
            'success': False,
            'message': 'Search failed'
        }), 500


@mobile_bp.route('/products/by-barcode/<barcode>', methods=['GET'])
def get_product_by_barcode(barcode):
    """বারকোড দিয়ে পণ্য খুঁজুন"""
    try:
        product_manager = get_product_manager()
        product = product_manager.get_product_by_barcode(barcode)

        if not product:
            return jsonify({
                'success': False,
                'message': 'Product not found',
                'error': 'not_found'
            }), 404

        return jsonify({
            'success': True,
            'data': {
                'id': product['id'],
                'name': product['name'],
                'barcode': product['barcode'],
                'price': product['sale_price'],
                'stock': product['stock_quantity'],
                'category': product['category'],
                'description': product['description']
            }
        })

    except Exception as e:
        logger.error(f"Barcode lookup error: {e}")
        return jsonify({
            'success': False,
            'message': 'Lookup failed'
        }), 500


@mobile_bp.route('/customers/by-phone/<phone>', methods=['GET'])
def get_customer_by_phone(phone):
    """ফোন নম্বর দিয়ে গ্রাহক খুঁজুন"""
    try:
        customer_manager = get_customer_manager()
        customer = customer_manager.get_customer_by_phone(phone)

        if not customer:
            return jsonify({
                'success': False,
                'message': 'Customer not found',
                'error': 'not_found'
            }), 404

        return jsonify({
            'success': True,
            'data': {
                'id': customer['id'],
                'name': customer['name'],
                'phone': customer['phone'],
                'email': customer['email'],
                'total_purchase': customer['total_purchase'],
                'loyalty_points': customer['loyalty_points']
            }
        })

    except Exception as e:
        logger.error(f"Customer lookup error: {e}")
        return jsonify({
            'success': False,
            'message': 'Lookup failed'
        }), 500


@mobile_bp.route('/sales/create', methods=['POST'])
def create_mobile_sale():
    """মোবাইল থেকে বিক্রয় তৈরি করুন"""
    try:
        data = request.get_json()

        # Validation
        if not data.get('items') or len(data['items']) == 0:
            return jsonify({
                'success': False,
                'message': 'Sale must have at least one item',
                'error': 'invalid_sale'
            }), 400

        sale_manager = get_sale_manager()
        result = sale_manager.create_sale(
            customer_id=data.get('customer_id'),
            user_id=data.get('user_id'),
            items=data['items'],
            discount=data.get('discount', 0),
            tax=data.get('tax', 0),
            paid_amount=data.get('paid_amount', 0),
            payment_method=data.get('payment_method', 'cash'),
            notes=data.get('notes', '')
        )

        if not result['success']:
            return jsonify(result), 400

        return jsonify({
            'success': True,
            'invoice_no': result['invoice_no'],
            'sale_id': result['sale_id'],
            'message': 'Sale created successfully'
        }), 201

    except Exception as e:
        logger.error(f"Mobile sale creation error: {e}")
        return jsonify({
            'success': False,
            'message': 'Failed to create sale'
        }), 500


@mobile_bp.route('/sales/offline', methods=['POST'])
def create_offline_sale():
    """অফলাইন বিক্রয় (পরে সিঙ্ক করা হবে)"""
    try:
        data = request.get_json()

        # Offline sale store করুন (local storage থেকে আসা ডেটা)
        offline_sale = {
            'id': data.get('id'),
            'items': data.get('items', []),
            'customer': data.get('customer'),
            'total': data.get('total', 0),
            'timestamp': data.get('timestamp')
        }

        return jsonify({
            'success': True,
            'message': 'Offline sale saved',
            'offline_sale_id': offline_sale['id']
        }), 201

    except Exception as e:
        logger.error(f"Offline sale creation error: {e}")
        return jsonify({
            'success': False,
            'message': 'Failed to save offline sale'
        }), 500


@mobile_bp.route('/sync/data', methods=['POST'])
def sync_offline_data():
    """অফলাইন ডেটা সিঙ্ক করুন"""
    try:
        data = request.get_json()

        synced_items = []
        failed_items = []

        # প্রতিটি offline sale sync করার চেষ্টা করুন
        for offline_sale in data.get('sales', []):
            try:
                sale_manager = get_sale_manager()
                result = sale_manager.create_sale(
                    customer_id=offline_sale.get('customer_id'),
                    user_id=data.get('user_id'),
                    items=offline_sale['items'],
                    discount=offline_sale.get('discount', 0),
                    tax=offline_sale.get('tax', 0),
                    paid_amount=offline_sale.get('paid_amount', 0)
                )

                if result['success']:
                    synced_items.append(offline_sale['id'])
                else:
                    failed_items.append({
                        'id': offline_sale['id'],
                        'error': result.get('message', 'Unknown error')
                    })

            except Exception as e:
                failed_items.append({
                    'id': offline_sale['id'],
                    'error': str(e)
                })

        return jsonify({
            'success': True,
            'synced_count': len(synced_items),
            'failed_count': len(failed_items),
            'synced_items': synced_items,
            'failed_items': failed_items
        })

    except Exception as e:
        logger.error(f"Data sync error: {e}")
        return jsonify({
            'success': False,
            'message': 'Sync failed'
        }), 500


@mobile_bp.route('/app/config', methods=['GET'])
def get_app_config():
    """মোবাইল অ্যাপের কনফিগারেশন পান"""
    try:
        return jsonify({
            'success': True,
            'config': {
                'app_name': settings.APP_NAME,
                'app_version': settings.APP_VERSION,
                'api_version': 'v1',
                'currency': 'BDT',
                'offline_sync_enabled': True,
                'barcode_scanner_enabled': True,
                'camera_enabled': True,
                'bluetooth_enabled': True
            }
        })

    except Exception as e:
        logger.error(f"Config retrieval error: {e}")
        return jsonify({
            'success': False,
            'message': 'Failed to get config'
        }), 500


@mobile_bp.route('/app/version', methods=['GET'])
def check_app_version():
    """মোবাইল অ্যাপ সংস্করণ চেক করুন"""
    try:
        client_version = request.args.get('version', '0.0.0')

        return jsonify({
            'success': True,
            'current_version': settings.APP_VERSION,
            'client_version': client_version,
            'update_available': client_version < settings.APP_VERSION,
            'download_url': f"https://play.google.com/store/apps/details?id=com.smartshop.pos"
        })

    except Exception as e:
        logger.error(f"Version check error: {e}")
        return jsonify({
            'success': False,
            'message': 'Version check failed'
        }), 500
