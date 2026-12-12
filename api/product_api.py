"""Product API (connection pending)."""
from flask import Blueprint, jsonify
product_bp = Blueprint('product', __name__)
def _pending(feature):
    return jsonify({
        'success': False,
        'status': 'connection_pending',
        'message': f'সংযোগ বাকি / Connection pending: {feature} API is not connected yet',
    }), 501

@product_bp.route('/products', methods=['GET'])
def get_products():
    return _pending('Products')
