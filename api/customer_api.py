"""Customer API (connection pending; no unauthenticated PII)."""
from flask import Blueprint, jsonify
customer_bp = Blueprint('customer', __name__)
def _pending(feature):
    return jsonify({
        'success': False,
        'status': 'connection_pending',
        'message': f'সংযোগ বাকি / Connection pending: {feature} API is not connected yet',
    }), 501

@customer_bp.route('/customers', methods=['GET'])
def get_customers():
    return _pending('Customers')
