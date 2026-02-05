"""Dashboard API Backend"""
from flask import Blueprint, jsonify
from sale.sale import get_sale_manager

dashboard_bp = Blueprint('dashboard', __name__)

@dashboard_bp.route('/dashboard/stats', methods=['GET'])
def get_dashboard_stats():
    sale_manager = get_sale_manager()
    summary = sale_manager.get_sales_summary()
    
    return jsonify({
        'total_sales': summary['total_sales'] if summary else 0,
        'total_revenue': summary['total_amount'] if summary else 0
    })
