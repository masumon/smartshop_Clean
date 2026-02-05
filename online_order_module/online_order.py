"""SmartShop POS - Online Order Management"""
from db import get_db
from utils import generate_order_no, get_current_datetime

class OnlineOrderManager:
    def __init__(self):
        self.db = get_db()
    
    def create_order(self, customer_id, items, delivery_address, total_amount):
        try:
            order_no = generate_order_no()
            tracking_id = f"TRK-{order_no}"
            
            query = "INSERT INTO online_orders (order_no, customer_id, total_amount, delivery_address, tracking_id, created_at) VALUES (?, ?, ?, ?, ?, ?)"
            self.db.execute(query, (order_no, customer_id, total_amount, delivery_address, tracking_id, get_current_datetime()))
            
            return {'success': True, 'order_no': order_no, 'tracking_id': tracking_id}
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    def get_order(self, order_no):
        return self.db.fetch_one("SELECT * FROM online_orders WHERE order_no = ?", (order_no,))
    
    def get_all_orders(self):
        return self.db.fetch_all("SELECT o.*, c.name as customer_name FROM online_orders o LEFT JOIN customers c ON o.customer_id = c.id ORDER BY o.created_at DESC")
    
    def update_order_status(self, order_id, delivery_status):
        delivered_at = get_current_datetime() if delivery_status == 'delivered' else None
        self.db.execute("UPDATE online_orders SET delivery_status = ?, delivered_at = ? WHERE id = ?", (delivery_status, delivered_at, order_id))
        return {'success': True}

order_manager = OnlineOrderManager()
def get_order_manager():
    return order_manager

def get_online_order_manager():
    """Alias for get_order_manager() - সামঞ্জস্যের জন্য"""
    return order_manager
