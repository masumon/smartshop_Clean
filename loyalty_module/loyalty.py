"""SmartShop POS - Loyalty Program"""
from db import get_db

class LoyaltyManager:
    def __init__(self):
        self.db = get_db()
    
    def get_customer_points(self, customer_id):
        query = "SELECT loyalty_points FROM customers WHERE id = ?"
        result = self.db.fetch_one(query, (customer_id,))
        return result['loyalty_points'] if result else 0
    
    def add_points(self, customer_id, points, description=''):
        current_points = self.get_customer_points(customer_id)
        new_points = current_points + points
        
        self.db.execute("UPDATE customers SET loyalty_points = ? WHERE id = ?", (new_points, customer_id))
        self.db.execute("""
            INSERT INTO loyalty_transactions (customer_id, points, transaction_type, description)
            VALUES (?, ?, 'earn', ?)
        """, (customer_id, points, description))
        
        return {'success': True, 'points': new_points}
    
    def redeem_points(self, customer_id, points):
        current_points = self.get_customer_points(customer_id)
        if current_points < points:
            return {'success': False, 'message': 'পর্যাপ্ত পয়েন্ট নেই'}
        
        new_points = current_points - points
        self.db.execute("UPDATE customers SET loyalty_points = ? WHERE id = ?", (new_points, customer_id))
        self.db.execute("""
            INSERT INTO loyalty_transactions (customer_id, points, transaction_type, description)
            VALUES (?, ?, 'redeem', 'Points redeemed')
        """, (customer_id, points))
        
        return {'success': True, 'points': new_points}

_loyalty_manager = None

def get_loyalty_manager():
    global _loyalty_manager
    if _loyalty_manager is None:
        _loyalty_manager = LoyaltyManager()
    return _loyalty_manager
