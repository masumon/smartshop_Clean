"""Admin Controls API"""
from flask import Blueprint, jsonify

admin_bp = Blueprint('admin', __name__)

@admin_bp.route('/admin/settings', methods=['GET'])
def get_settings():
    return jsonify({'settings': {}})
