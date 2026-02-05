"""SmartShop POS - Sales Report"""
from db import get_db
from datetime import datetime, timedelta

class SalesReport:
    def __init__(self):
        self.db = get_db()
    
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
        """Get summary statistics for date range"""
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
        result = self.db.fetch_one(query, (start_date, end_date))
        return result if result else {
            'total_sales': 0, 'total_amount': 0, 'total_paid': 0,
            'total_due': 0, 'total_discount': 0, 'total_tax': 0, 'avg_sale': 0
        }
    
    def get_today_summary(self):
        """Get today's summary"""
        today = datetime.now().strftime('%Y-%m-%d')
        return self.get_summary(today, today)

def generate_sales_report(start_date, end_date):
    """Generate sales report for date range"""
    report = SalesReport()
    return report.get_summary(start_date, end_date)
