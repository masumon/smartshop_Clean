"""Loyalty Report"""
from db import get_db

class LoyaltyReport:
    def __init__(self):
        self.db = get_db()
    
    def get_loyalty_report(self):
        """Get loyalty program report"""
        query = """
            SELECT c.id, c.name, c.loyalty_points, c.total_purchase, 
                   COUNT(s.id) as total_purchases
            FROM customers c
            LEFT JOIN sales s ON c.id = s.customer_id
            WHERE c.loyalty_points > 0
            GROUP BY c.id
            ORDER BY c.loyalty_points DESC
        """
        return self.db.fetch_all(query)
    
    def get_loyalty_summary(self):
        """Get loyalty program statistics"""
        query = """
            SELECT 
                COUNT(*) as total_members,
                SUM(loyalty_points) as total_points,
                AVG(loyalty_points) as avg_points,
                MAX(loyalty_points) as max_points,
                COUNT(CASE WHEN loyalty_points > 0 THEN 1 END) as active_members
            FROM customers
            WHERE loyalty_points > 0
        """
        result = self.db.fetch_one(query)
        return result if result else {
            'total_members': 0,
            'total_points': 0,
            'avg_points': 0,
            'max_points': 0,
            'active_members': 0
        }
    
    def get_top_loyalty_members(self, limit=10):
        """Get top loyalty members"""
        query = "SELECT * FROM customers WHERE loyalty_points > 0 ORDER BY loyalty_points DESC LIMIT ?"
        return self.db.fetch_all(query, (limit,))

def generate_loyalty_report():
    """Generate loyalty report"""
    report = LoyaltyReport()
    return report.get_loyalty_summary()
