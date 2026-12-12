"""Dashboard API Backend (connection pending; no unauthenticated stats)."""
from flask import Blueprint, jsonify
dashboard_bp = Blueprint('dashboard', __name__)
def _pending(feature):
    return jsonify({
        'success': False,
        'status': 'connection_pending',
        'message': f'সংযোগ বাকি / Connection pending: {feature} API is not connected yet',
    }), 501

@dashboard_bp.route('/dashboard/stats', methods=['GET'])
def get_dashboard_stats():
    return _pending('Dashboard')
