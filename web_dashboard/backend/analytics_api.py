"""Analytics API (connection pending)."""
from flask import Blueprint, jsonify
analytics_bp = Blueprint('analytics', __name__)
def _pending(feature):
    return jsonify({
        'success': False,
        'status': 'connection_pending',
        'message': f'সংযোগ বাকি / Connection pending: {feature} API is not connected yet',
    }), 501

@analytics_bp.route('/analytics/overview', methods=['GET'])
def get_analytics():
    return _pending('Analytics')
