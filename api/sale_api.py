"""Sale API (connection pending; no unauthenticated sale creation)."""
from flask import Blueprint, jsonify
sale_bp = Blueprint('sale', __name__)
def _pending(feature):
    return jsonify({
        'success': False,
        'status': 'connection_pending',
        'message': f'সংযোগ বাকি / Connection pending: {feature} API is not connected yet',
    }), 501

@sale_bp.route('/sales', methods=['POST'])
def create_sale():
    return _pending('Sales')
