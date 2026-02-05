"""
SmartShop POS - Analytics API Endpoints
অ্যানালিটিক্স ডেটা API
"""
import logging
from flask import Blueprint, jsonify, request
from analytics.analytics_engine import get_analytics_dashboard
from auth.permission_middleware import require_permission

logger = logging.getLogger(__name__)

analytics_bp = Blueprint('analytics', __name__, url_prefix='/api/analytics')


@analytics_bp.route('/dashboard', methods=['GET'])
@require_permission('view_report')
def get_dashboard():
    """সম্পূর্ণ অ্যানালিটিক্স ড্যাশবোর্ড ডেটা"""
    try:
        dashboard = get_analytics_dashboard()
        data = dashboard.get_dashboard_data()

        return jsonify({
            'success': True,
            'data': data,
            'timestamp': __import__('datetime').datetime.now().isoformat()
        })

    except Exception as e:
        logger.error(f"Error getting analytics dashboard: {e}")
        return jsonify({
            'success': False,
            'message': 'Failed to fetch analytics',
            'error': str(e)
        }), 500


@analytics_bp.route('/sales/summary', methods=['GET'])
@require_permission('view_report')
def get_sales_summary():
    """বিক্রয় সারাংশ"""
    try:
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')

        dashboard = get_analytics_dashboard()
        summary = dashboard.sales.get_sales_summary(start_date, end_date)

        return jsonify({
            'success': True,
            'data': summary
        })

    except Exception as e:
        logger.error(f"Error getting sales summary: {e}")
        return jsonify({
            'success': False,
            'message': 'Failed to fetch sales summary'
        }), 500


@analytics_bp.route('/sales/daily', methods=['GET'])
@require_permission('view_report')
def get_daily_sales():
    """দৈনিক বিক্রয় ডেটা"""
    try:
        days = int(request.args.get('days', 30))
        max_days = 365

        if days > max_days:
            days = max_days

        dashboard = get_analytics_dashboard()
        daily_data = dashboard.sales.get_daily_sales(days)

        return jsonify({
            'success': True,
            'data': daily_data,
            'period_days': days
        })

    except Exception as e:
        logger.error(f"Error getting daily sales: {e}")
        return jsonify({
            'success': False,
            'message': 'Failed to fetch daily sales'
        }), 500


@analytics_bp.route('/sales/top-products', methods=['GET'])
@require_permission('view_report')
def get_top_products():
    """সবচেয়ে বেশি বিক্রিত পণ্য"""
    try:
        limit = int(request.args.get('limit', 10))

        if limit > 100:
            limit = 100

        dashboard = get_analytics_dashboard()
        products = dashboard.sales.get_top_products(limit)

        return jsonify({
            'success': True,
            'data': products
        })

    except Exception as e:
        logger.error(f"Error getting top products: {e}")
        return jsonify({
            'success': False,
            'message': 'Failed to fetch top products'
        }), 500


@analytics_bp.route('/customers/summary', methods=['GET'])
@require_permission('view_report')
def get_customer_summary():
    """গ্রাহক সারাংশ"""
    try:
        dashboard = get_analytics_dashboard()
        summary = dashboard.customers.get_customer_summary()

        return jsonify({
            'success': True,
            'data': summary
        })

    except Exception as e:
        logger.error(f"Error getting customer summary: {e}")
        return jsonify({
            'success': False,
            'message': 'Failed to fetch customer summary'
        }), 500


@analytics_bp.route('/customers/top', methods=['GET'])
@require_permission('view_report')
def get_top_customers():
    """সবচেয়ে বেশি খরিদকারী গ্রাহক"""
    try:
        limit = int(request.args.get('limit', 10))

        if limit > 100:
            limit = 100

        dashboard = get_analytics_dashboard()
        customers = dashboard.customers.get_top_customers(limit)

        return jsonify({
            'success': True,
            'data': customers
        })

    except Exception as e:
        logger.error(f"Error getting top customers: {e}")
        return jsonify({
            'success': False,
            'message': 'Failed to fetch top customers'
        }), 500


@analytics_bp.route('/inventory/summary', methods=['GET'])
@require_permission('view_report')
def get_inventory_summary():
    """ইনভেন্টরি সারাংশ"""
    try:
        dashboard = get_analytics_dashboard()
        summary = dashboard.inventory.get_inventory_summary()

        return jsonify({
            'success': True,
            'data': summary
        })

    except Exception as e:
        logger.error(f"Error getting inventory summary: {e}")
        return jsonify({
            'success': False,
            'message': 'Failed to fetch inventory summary'
        }), 500


@analytics_bp.route('/inventory/low-stock', methods=['GET'])
@require_permission('view_report')
def get_low_stock():
    """কম স্টকের পণ্য"""
    try:
        limit = int(request.args.get('limit', 20))

        if limit > 500:
            limit = 500

        dashboard = get_analytics_dashboard()
        products = dashboard.inventory.get_low_stock_products(limit)

        return jsonify({
            'success': True,
            'data': products
        })

    except Exception as e:
        logger.error(f"Error getting low stock products: {e}")
        return jsonify({
            'success': False,
            'message': 'Failed to fetch low stock products'
        }), 500


@analytics_bp.route('/financial/summary', methods=['GET'])
@require_permission('view_report')
@require_permission('export_report')
def get_financial_summary():
    """আর্থিক সারাংশ"""
    try:
        dashboard = get_analytics_dashboard()
        summary = dashboard.financial.get_financial_summary()

        return jsonify({
            'success': True,
            'data': summary
        })

    except Exception as e:
        logger.error(f"Error getting financial summary: {e}")
        return jsonify({
            'success': False,
            'message': 'Failed to fetch financial summary'
        }), 500


@analytics_bp.route('/financial/expenses', methods=['GET'])
@require_permission('view_report')
def get_expense_breakdown():
    """খরচ বিভাজন"""
    try:
        dashboard = get_analytics_dashboard()
        expenses = dashboard.financial.get_expense_breakdown()

        return jsonify({
            'success': True,
            'data': expenses
        })

    except Exception as e:
        logger.error(f"Error getting expense breakdown: {e}")
        return jsonify({
            'success': False,
            'message': 'Failed to fetch expense breakdown'
        }), 500
