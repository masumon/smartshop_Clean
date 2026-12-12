"""
SmartShop POS - Advanced Analytics Engine
ব্যবসায়িক ডেটা বিশ্লেষণ এবং রিপোর্টিং
"""
import logging
from typing import Dict, List, Tuple, Any, Optional
from datetime import datetime, timedelta
from db import get_db
import json

logger = logging.getLogger(__name__)


class SalesAnalytics:
    """বিক্রয় সম্পর্কিত analytics"""

    def __init__(self):
        self.db = get_db()

    def get_sales_summary(self, start_date: str = None, end_date: str = None) -> Dict:
        """বিক্রয় সারাংশ পান"""
        if not start_date:
            start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
        if not end_date:
            end_date = datetime.now().strftime('%Y-%m-%d')

        try:
            query = """
                SELECT
                    COUNT(*) as total_sales,
                    SUM(total_amount) as total_revenue,
                    AVG(total_amount) as avg_sale_value,
                    SUM(discount) as total_discount,
                    SUM(tax) as total_tax
                FROM sales
                WHERE DATE(created_at) BETWEEN ? AND ?
            """
            result = self.db.fetch_one(query, (start_date, end_date))

            return {
                'period': f"{start_date} to {end_date}",
                'total_sales': result['total_sales'] or 0,
                'total_revenue': round(result['total_revenue'] or 0, 2),
                'avg_sale_value': round(result['avg_sale_value'] or 0, 2),
                'total_discount': round(result['total_discount'] or 0, 2),
                'total_tax': round(result['total_tax'] or 0, 2)
            }

        except Exception as e:
            logger.error(f"Error getting sales summary: {e}")
            return {}

    def get_daily_sales(self, days: int = 30) -> List[Dict]:
        """দৈনিক বিক্রয় ডেটা পান"""
        try:
            query = """
                SELECT
                    DATE(created_at) as date,
                    COUNT(*) as sales_count,
                    SUM(total_amount) as total_revenue,
                    SUM(discount) as discount
                FROM sales
                WHERE DATE(created_at) >= DATE('now', '-' || ? || ' days')
                GROUP BY DATE(created_at)
                ORDER BY date DESC
            """
            results = self.db.fetch_all(query, (days,))

            return [
                {
                    'date': row['date'],
                    'sales_count': row['sales_count'],
                    'total_revenue': round(row['total_revenue'] or 0, 2),
                    'discount': round(row['discount'] or 0, 2)
                }
                for row in results
            ]

        except Exception as e:
            logger.error(f"Error getting daily sales: {e}")
            return []

    def get_top_products(self, limit: int = 10) -> List[Dict]:
        """সবচেয়ে বেশি বিক্রিত পণ্য"""
        try:
            query = """
                SELECT
                    p.id,
                    p.name,
                    SUM(si.quantity) as total_quantity,
                    SUM(si.total_price) as total_revenue,
                    COUNT(DISTINCT si.sale_id) as sale_count
                FROM sale_items si
                JOIN products p ON si.product_id = p.id
                GROUP BY p.id, p.name
                ORDER BY total_revenue DESC
                LIMIT ?
            """
            results = self.db.fetch_all(query, (limit,))

            return [
                {
                    'product_id': row['id'],
                    'product_name': row['name'],
                    'quantity_sold': row['total_quantity'],
                    'total_revenue': round(row['total_revenue'] or 0, 2),
                    'sale_count': row['sale_count']
                }
                for row in results
            ]

        except Exception as e:
            logger.error(f"Error getting top products: {e}")
            return []

    def get_sales_by_payment_method(self) -> Dict:
        """পেমেন্ট পদ্ধতি অনুযায়ী বিক্রয়"""
        try:
            query = """
                SELECT
                    payment_method,
                    COUNT(*) as transaction_count,
                    SUM(total_amount) as total_amount,
                    AVG(total_amount) as avg_amount
                FROM sales
                WHERE payment_method IS NOT NULL
                GROUP BY payment_method
            """
            results = self.db.fetch_all(query)

            return {
                row['payment_method']: {
                    'transaction_count': row['transaction_count'],
                    'total_amount': round(row['total_amount'] or 0, 2),
                    'avg_amount': round(row['avg_amount'] or 0, 2)
                }
                for row in results
            }

        except Exception as e:
            logger.error(f"Error getting sales by payment method: {e}")
            return {}


class CustomerAnalytics:
    """গ্রাহক সম্পর্কিত analytics"""

    def __init__(self):
        self.db = get_db()

    def get_customer_summary(self) -> Dict:
        """গ্রাহক সারাংশ"""
        try:
            query = """
                SELECT
                    COUNT(*) as total_customers,
                    COUNT(CASE WHEN is_active = 1 THEN 1 END) as active_customers,
                    AVG(total_purchase) as avg_customer_value,
                    SUM(total_purchase) as total_spent
                FROM customers
            """
            result = self.db.fetch_one(query)

            return {
                'total_customers': result['total_customers'] or 0,
                'active_customers': result['active_customers'] or 0,
                'avg_customer_value': round(result['avg_customer_value'] or 0, 2),
                'total_spent': round(result['total_spent'] or 0, 2)
            }

        except Exception as e:
            logger.error(f"Error getting customer summary: {e}")
            return {}

    def get_top_customers(self, limit: int = 10) -> List[Dict]:
        """সবচেয়ে বেশি খরিদকারী গ্রাহক"""
        try:
            query = """
                SELECT
                    c.id,
                    c.name,
                    c.phone,
                    c.total_purchase,
                    COUNT(s.id) as purchase_count
                FROM customers c
                LEFT JOIN sales s ON c.id = s.customer_id
                WHERE c.is_active = 1
                GROUP BY c.id, c.name, c.phone, c.total_purchase
                ORDER BY c.total_purchase DESC
                LIMIT ?
            """
            results = self.db.fetch_all(query, (limit,))

            return [
                {
                    'customer_id': row['id'],
                    'customer_name': row['name'],
                    'phone': row['phone'],
                    'total_purchase': round(row['total_purchase'] or 0, 2),
                    'purchase_count': row['purchase_count']
                }
                for row in results
            ]

        except Exception as e:
            logger.error(f"Error getting top customers: {e}")
            return []

    def get_customer_retention(self, days: int = 30) -> Dict:
        """গ্রাহক ধারণ বিশ্লেষণ"""
        try:
            query = """
                SELECT
                    COUNT(DISTINCT customer_id) as repeat_customers,
                    COUNT(DISTINCT CASE WHEN
                        DATE(created_at) >= DATE('now', '-' || ? || ' days')
                    THEN customer_id END) as recent_buyers
                FROM sales
                WHERE customer_id IS NOT NULL
            """
            result = self.db.fetch_one(query, (days,))

            repeat = result['repeat_customers'] or 0
            recent = result['recent_buyers'] or 0

            retention_rate = (repeat / recent * 100) if recent > 0 else 0

            return {
                'repeat_customers': repeat,
                'recent_buyers': recent,
                'retention_rate': round(retention_rate, 2)
            }

        except Exception as e:
            logger.error(f"Error calculating customer retention: {e}")
            return {}


class InventoryAnalytics:
    """ইনভেন্টরি সম্পর্কিত analytics"""

    def __init__(self):
        self.db = get_db()

    def get_inventory_summary(self) -> Dict:
        """ইনভেন্টরি সারাংশ"""
        try:
            query = """
                SELECT
                    COUNT(*) as total_products,
                    COUNT(CASE WHEN stock_quantity > 0 THEN 1 END) as in_stock,
                    COUNT(CASE WHEN stock_quantity <= low_stock_alert THEN 1 END) as low_stock,
                    COUNT(CASE WHEN stock_quantity = 0 THEN 1 END) as out_of_stock,
                    SUM(stock_quantity * sale_price) as inventory_value
                FROM products
                WHERE is_active = 1
            """
            result = self.db.fetch_one(query)

            return {
                'total_products': result['total_products'] or 0,
                'in_stock': result['in_stock'] or 0,
                'low_stock': result['low_stock'] or 0,
                'out_of_stock': result['out_of_stock'] or 0,
                'inventory_value': round(result['inventory_value'] or 0, 2)
            }

        except Exception as e:
            logger.error(f"Error getting inventory summary: {e}")
            return {}

    def get_low_stock_products(self, limit: int = 20) -> List[Dict]:
        """কম স্টকের পণ্য"""
        try:
            query = """
                SELECT
                    id,
                    name,
                    stock_quantity,
                    low_stock_alert,
                    sale_price,
                    stock_quantity * sale_price as stock_value
                FROM products
                WHERE stock_quantity <= low_stock_alert AND is_active = 1
                ORDER BY stock_quantity ASC
                LIMIT ?
            """
            results = self.db.fetch_all(query, (limit,))

            return [
                {
                    'product_id': row['id'],
                    'product_name': row['name'],
                    'current_stock': row['stock_quantity'],
                    'alert_level': row['low_stock_alert'],
                    'price': round(row['sale_price'], 2),
                    'stock_value': round(row['stock_value'] or 0, 2)
                }
                for row in results
            ]

        except Exception as e:
            logger.error(f"Error getting low stock products: {e}")
            return []

    def get_stock_turnover(self) -> List[Dict]:
        """স্টক টার্নওভার রেট"""
        try:
            query = """
                SELECT
                    p.id,
                    p.name,
                    COUNT(si.id) as total_sold,
                    SUM(si.quantity) as total_quantity,
                    p.stock_quantity as current_stock
                FROM products p
                LEFT JOIN sale_items si ON p.id = si.product_id
                WHERE p.is_active = 1
                GROUP BY p.id, p.name, p.stock_quantity
                ORDER BY total_quantity DESC
            """
            results = self.db.fetch_all(query)

            return [
                {
                    'product_id': row['id'],
                    'product_name': row['name'],
                    'times_sold': row['total_sold'] or 0,
                    'quantity_sold': row['total_quantity'] or 0,
                    'current_stock': row['current_stock']
                }
                for row in results
            ]

        except Exception as e:
            logger.error(f"Error getting stock turnover: {e}")
            return []


class FinancialAnalytics:
    """আর্থিক বিশ্লেষণ"""

    def __init__(self):
        self.db = get_db()

    def get_financial_summary(self) -> Dict:
        """আর্থিক সারাংশ"""
        try:
            sales_query = """
                SELECT
                    SUM(total_amount) as total_sales,
                    SUM(discount) as total_discount,
                    SUM(tax) as total_tax,
                    SUM(paid_amount) as total_paid,
                    SUM(due_amount) as total_due
                FROM sales
            """
            sales = self.db.fetch_one(sales_query)

            expenses_query = "SELECT SUM(amount) as total_expenses FROM expenses"
            expenses = self.db.fetch_one(expenses_query)

            total_sales = sales['total_sales'] or 0
            total_expenses = expenses['total_expenses'] or 0
            net_profit = total_sales - total_expenses

            return {
                'total_sales': round(total_sales, 2),
                'total_discount': round(sales['total_discount'] or 0, 2),
                'total_tax': round(sales['total_tax'] or 0, 2),
                'total_paid': round(sales['total_paid'] or 0, 2),
                'total_due': round(sales['total_due'] or 0, 2),
                'total_expenses': round(total_expenses, 2),
                'net_profit': round(net_profit, 2),
                'profit_margin': round((net_profit / total_sales * 100) if total_sales > 0 else 0, 2)
            }

        except Exception as e:
            logger.error(f"Error getting financial summary: {e}")
            return {}

    def get_expense_breakdown(self) -> Dict:
        """খরচ বিভাজন"""
        try:
            query = """
                SELECT
                    ec.name as category,
                    COUNT(e.id) as expense_count,
                    SUM(e.amount) as total_amount,
                    AVG(e.amount) as avg_amount
                FROM expenses e
                JOIN expense_categories ec ON e.category_id = ec.id
                GROUP BY ec.name
                ORDER BY total_amount DESC
            """
            results = self.db.fetch_all(query)

            return {
                row['category']: {
                    'count': row['expense_count'],
                    'total': round(row['total_amount'] or 0, 2),
                    'average': round(row['avg_amount'] or 0, 2)
                }
                for row in results
            }

        except Exception as e:
            logger.error(f"Error getting expense breakdown: {e}")
            return {}

    def get_daily_profit(self, start_date: str = None,
                         end_date: str = None) -> List[Dict]:
        """Per-day profit series for charts: revenue - COGS - expenses.

        Real rows from the DB; every day in the range is present (zeros
        when nothing happened) so a chart never shows invented points.
        COGS uses each product's current purchase_price (see
        report.finance_report for the caveat).
        """
        from datetime import datetime as _dt, timedelta as _td
        if not start_date:
            start_date = (_dt.now() - _td(days=30)).strftime('%Y-%m-%d')
        if not end_date:
            end_date = _dt.now().strftime('%Y-%m-%d')
        try:
            revenue = self.db.fetch_all(
                "SELECT DATE(created_at) AS day, "
                "SUM(total_amount) AS revenue FROM sales "
                "WHERE DATE(created_at) BETWEEN ? AND ? "
                "AND (status IS NULL OR status NOT IN "
                "('cancelled', 'void', 'refunded')) "
                "GROUP BY DATE(created_at)", (start_date, end_date))
            cogs = self.db.fetch_all(
                "SELECT DATE(s.created_at) AS day, "
                "SUM(si.quantity * p.purchase_price) AS cogs "
                "FROM sale_items si JOIN sales s ON si.sale_id = s.id "
                "JOIN products p ON si.product_id = p.id "
                "WHERE DATE(s.created_at) BETWEEN ? AND ? "
                "AND (s.status IS NULL OR s.status NOT IN "
                "('cancelled', 'void', 'refunded')) "
                "GROUP BY DATE(s.created_at)", (start_date, end_date))
            expenses = self.db.fetch_all(
                "SELECT DATE(COALESCE(expense_date, created_at)) AS day, "
                "SUM(amount) AS expenses FROM expenses "
                "WHERE DATE(COALESCE(expense_date, created_at)) "
                "BETWEEN ? AND ? "
                "GROUP BY DATE(COALESCE(expense_date, created_at))",
                (start_date, end_date))
            by_day = {}
            for row in revenue:
                by_day.setdefault(row['day'], {})['revenue'] = \
                    row['revenue'] or 0
            for row in cogs:
                by_day.setdefault(row['day'], {})['cogs'] = row['cogs'] or 0
            for row in expenses:
                by_day.setdefault(row['day'], {})['expenses'] = \
                    row['expenses'] or 0
            start = _dt.strptime(start_date, '%Y-%m-%d').date()
            end = _dt.strptime(end_date, '%Y-%m-%d').date()
            series, day = [], start
            while day <= end:
                values = by_day.get(day.isoformat(), {})
                rev = values.get('revenue', 0)
                cost = values.get('cogs', 0)
                exp = values.get('expenses', 0)
                series.append({
                    'date': day.isoformat(),
                    'revenue': round(rev, 2),
                    'cogs': round(cost, 2),
                    'expenses': round(exp, 2),
                    'net_profit': round(rev - cost - exp, 2),
                })
                day += _td(days=1)
            return series
        except Exception as e:
            logger.error(f"Error getting daily profit: {e}")
            return []


class AnalyticsDashboard:
    """সম্পূর্ণ অ্যানালিটিক্স ড্যাশবোর্ড"""

    def __init__(self):
        self.sales = SalesAnalytics()
        self.customers = CustomerAnalytics()
        self.inventory = InventoryAnalytics()
        self.financial = FinancialAnalytics()

    def get_dashboard_data(self) -> Dict:
        """সম্পূর্ণ ড্যাশবোর্ড ডেটা পান"""
        return {
            'sales': {
                'summary': self.sales.get_sales_summary(),
                'daily': self.sales.get_daily_sales(30),
                'top_products': self.sales.get_top_products(10),
                'by_payment_method': self.sales.get_sales_by_payment_method()
            },
            'customers': {
                'summary': self.customers.get_customer_summary(),
                'top_customers': self.customers.get_top_customers(10),
                'retention': self.customers.get_customer_retention()
            },
            'inventory': {
                'summary': self.inventory.get_inventory_summary(),
                'low_stock': self.inventory.get_low_stock_products(20),
                'turnover': self.inventory.get_stock_turnover()
            },
            'financial': {
                'summary': self.financial.get_financial_summary(),
                'expenses': self.financial.get_expense_breakdown(),
                'daily_profit': self.financial.get_daily_profit()
            }
        }


# Global instance
_analytics_dashboard = None


def get_analytics_dashboard() -> AnalyticsDashboard:
    """গ্লোবাল AnalyticsDashboard পান"""
    global _analytics_dashboard
    if _analytics_dashboard is None:
        _analytics_dashboard = AnalyticsDashboard()
    return _analytics_dashboard
