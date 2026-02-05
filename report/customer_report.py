"""Customer Reports"""
from db import get_db

class CustomerReport:
    def __init__(self):
        self.db = get_db()
    
    def get_customer_report(self):
        """Get all customers sorted by total purchase"""
        return self.db.fetch_all("SELECT * FROM customers ORDER BY total_purchase DESC")
    
    def get_top_customers(self, limit=10):
        """Get top customers by purchase amount"""
        query = "SELECT * FROM customers ORDER BY total_purchase DESC LIMIT ?"
        return self.db.fetch_all(query, (limit,))
    
    def get_customer_summary(self):
        """Get customer statistics"""
        query = """
            SELECT 
                COUNT(*) as total_customers,
                SUM(total_purchase) as total_purchase_amount,
                AVG(total_purchase) as avg_purchase,
                MAX(total_purchase) as highest_purchase,
                SUM(loyalty_points) as total_loyalty_points
            FROM customers
        """
        result = self.db.fetch_one(query)
        return result if result else {
            'total_customers': 0,
            'total_purchase_amount': 0,
            'avg_purchase': 0,
            'highest_purchase': 0,
            'total_loyalty_points': 0
        }
    
    def get_new_customers(self, days=30):
        """Get customers created in last N days"""
        query = """
            SELECT * FROM customers 
            WHERE DATE(created_at) >= DATE('now', '-' || ? || ' days')
            ORDER BY created_at DESC
        """
        return self.db.fetch_all(query, (days,))

def get_customer_report():
    """Get customer report"""
    report = CustomerReport()
    return report.get_customer_report()
