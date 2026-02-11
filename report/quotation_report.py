"""Quotation Report"""
from db import get_db
from datetime import datetime

class QuotationReport:
    def __init__(self):
        self.db = get_db()
    
    def get_quotation_report(self, start_date, end_date):
        """Get quotation report for date range"""
        query = """
            SELECT q.*, c.name as customer_name
            FROM quotations q
            LEFT JOIN customers c ON q.customer_id = c.id
            WHERE DATE(q.created_at) BETWEEN ? AND ?
            ORDER BY q.created_at DESC
        """
        return self.db.fetch_all(query, (start_date, end_date))
    
    def get_quotation_summary(self, start_date, end_date):
        """Get quotation statistics"""
        query = """
            SELECT 
                COUNT(*) as total_quotations,
                COUNT(CASE WHEN status = 'pending' THEN 1 END) as pending,
                COUNT(CASE WHEN status = 'converted' THEN 1 END) as converted,
                COUNT(CASE WHEN status = 'rejected' THEN 1 END) as rejected,
                SUM(total_amount) as total_value
            FROM quotations
            WHERE DATE(created_at) BETWEEN ? AND ?
        """
        result = self.db.fetch_one(query, (start_date, end_date))
        return result if result else {
            'total_quotations': 0,
            'pending': 0,
            'converted': 0,
            'rejected': 0,
            'total_value': 0
        }
    
    def get_conversion_rate(self, start_date, end_date):
        """Get quotation conversion rate"""
        total = self.db.fetch_one(
            "SELECT COUNT(*) as count FROM quotations WHERE DATE(created_at) BETWEEN ? AND ?",
            (start_date, end_date)
        )
        converted = self.db.fetch_one(
            "SELECT COUNT(*) as count FROM quotations WHERE status = 'converted' AND DATE(created_at) BETWEEN ? AND ?",
            (start_date, end_date)
        )
        
        total_count = total['count'] if total else 0
        converted_count = converted['count'] if converted else 0
        
        return {
            'total': total_count,
            'converted': converted_count,
            'conversion_rate': (converted_count / total_count * 100) if total_count > 0 else 0
        }

def generate_quotation_report(start_date, end_date):
    """Generate quotation report"""
    report = QuotationReport()
    return report.get_quotation_summary(start_date, end_date)
