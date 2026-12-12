"""SmartShop POS - Sales Report (real figures from the local DB)."""
from datetime import datetime, timedelta

from core.money import quantize_bdt, to_decimal
from db import get_db


def _validate_range(start_date, end_date):
    try:
        start = datetime.strptime(str(start_date), "%Y-%m-%d").date()
        end = datetime.strptime(str(end_date), "%Y-%m-%d").date()
    except (ValueError, TypeError) as exc:
        raise ValueError("Dates must be YYYY-MM-DD") from exc
    if start > end:
        raise ValueError("start_date must not be after end_date")
    return start.isoformat(), end.isoformat()


def _money(value):
    return float(quantize_bdt(to_decimal(value)))


class SalesReport:
    def __init__(self, db=None):
        self.db = db or get_db()

    def get_daily_report(self, date):
        query = """
            SELECT s.*, c.name as customer_name, u.full_name as user_name
            FROM sales s
            LEFT JOIN customers c ON s.customer_id = c.id
            LEFT JOIN users u ON s.user_id = u.id
            WHERE DATE(s.created_at) = ?
            ORDER BY s.created_at DESC
        """
        return self.db.fetch_all(query, (date,))

    def get_monthly_report(self, year, month):
        query = """
            SELECT s.*, c.name as customer_name
            FROM sales s
            LEFT JOIN customers c ON s.customer_id = c.id
            WHERE strftime('%Y', s.created_at) = ?
            AND strftime('%m', s.created_at) = ?
            ORDER BY s.created_at DESC
        """
        return self.db.fetch_all(query, (str(year), f'{month:02d}'))

    def get_range_report(self, start_date, end_date):
        """Get sales report for date range"""
        start_date, end_date = _validate_range(start_date, end_date)
        query = """
            SELECT s.*, c.name as customer_name, u.full_name as user_name
            FROM sales s
            LEFT JOIN customers c ON s.customer_id = c.id
            LEFT JOIN users u ON s.user_id = u.id
            WHERE DATE(s.created_at) BETWEEN ? AND ?
            ORDER BY s.created_at DESC
        """
        return self.db.fetch_all(query, (start_date, end_date))

    def get_summary(self, start_date, end_date):
        """Summary statistics for a date range; zeros on an empty range
        (SUM returns NULL on no rows — coerced to 0, never None)."""
        start_date, end_date = _validate_range(start_date, end_date)
        query = """
            SELECT
                COUNT(*) as total_sales,
                SUM(total_amount) as total_amount,
                SUM(paid_amount) as total_paid,
                SUM(due_amount) as total_due,
                SUM(discount) as total_discount,
                SUM(tax) as total_tax,
                AVG(total_amount) as avg_sale
            FROM sales
            WHERE DATE(created_at) BETWEEN ? AND ?
        """
        result = self.db.fetch_one(query, (start_date, end_date)) or {}
        return {
            'total_sales': int(result.get('total_sales') or 0),
            'total_amount': _money(result.get('total_amount')),
            'total_paid': _money(result.get('total_paid')),
            'total_due': _money(result.get('total_due')),
            'total_discount': _money(result.get('total_discount')),
            'total_tax': _money(result.get('total_tax')),
            'avg_sale': _money(result.get('avg_sale')),
        }

    def get_today_summary(self):
        """Get today's summary"""
        today = datetime.now().strftime('%Y-%m-%d')
        return self.get_summary(today, today)


def generate_sales_report(start_date, end_date):
    """Generate sales report for date range"""
    report = SalesReport()
    return report.get_summary(start_date, end_date)
