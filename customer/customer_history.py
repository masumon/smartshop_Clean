"""SmartShop POS - Customer History"""
from db import get_db

class CustomerHistory:
    def __init__(self):
        self.db = get_db()
    
    def get_purchase_history(self, customer_id, limit=50):
        return self.db.fetch_all("""
            SELECT * FROM sales
            WHERE customer_id = ?
            ORDER BY created_at DESC
            LIMIT ?
        """, (customer_id, limit))
    
    def get_customer_stats(self, customer_id):
        result = self.db.fetch_one("""
            SELECT COUNT(*) as total_orders, SUM(total_amount) as total_spent
            FROM sales WHERE customer_id = ?
        """, (customer_id,))
        return result if result else {'total_orders': 0, 'total_spent': 0}
