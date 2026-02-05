"""Analytics API"""
from flask import Blueprint, jsonify

analytics_bp = Blueprint('analytics', __name__)

@analytics_bp.route('/analytics/overview', methods=['GET'])
def get_analytics():
    return jsonify({'data': 'Analytics data'})
