"""Order API"""
from flask import Blueprint, request, jsonify
from online_order_module.online_order import get_order_manager

order_bp = Blueprint('order', __name__)

@order_bp.route('/orders', methods=['GET'])
def get_orders():
    return jsonify({'orders': []})
