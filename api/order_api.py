"""Order API (connection pending)."""
from flask import Blueprint, jsonify
order_bp = Blueprint('order', __name__)
def _pending(feature):
    return jsonify({
        'success': False,
        'status': 'connection_pending',
        'message': f'সংযোগ বাকি / Connection pending: {feature} API is not connected yet',
    }), 501

@order_bp.route('/orders', methods=['GET'])
def get_orders():
    return _pending('Orders')
