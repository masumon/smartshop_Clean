"""Admin Controls API (connection pending)."""
from flask import Blueprint, jsonify
admin_bp = Blueprint('admin', __name__)
def _pending(feature):
    return jsonify({
        'success': False,
        'status': 'connection_pending',
        'message': f'সংযোগ বাকি / Connection pending: {feature} API is not connected yet',
    }), 501

@admin_bp.route('/admin/settings', methods=['GET'])
def get_settings():
    return _pending('Admin settings')
