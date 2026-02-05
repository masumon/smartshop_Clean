"""SmartShop POS - Quotation Management"""
from db import get_db
from datetime import datetime, timedelta

class QuotationManager:
    def __init__(self):
        self.db = get_db()
    
    def get_all_quotations(self):
        query = """
            SELECT q.*, c.name as customer_name
            FROM quotations q
            LEFT JOIN customers c ON q.customer_id = c.id
            ORDER BY q.created_at DESC
        """
        return self.db.fetch_all(query)
    
    def create_quotation(self, customer_id, user_id, items, discount=0, tax=0, valid_days=30):
        total = sum(item['price'] * item['quantity'] for item in items)
        quotation_no = f"QT-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        valid_until = (datetime.now() + timedelta(days=valid_days)).strftime('%Y-%m-%d')
        
        query = """
            INSERT INTO quotations (quotation_no, customer_id, user_id, total_amount, discount, tax, valid_until)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """
        quotation_id = self.db.execute(query, (quotation_no, customer_id, user_id, total, discount, tax, valid_until))
        
        for item in items:
            self.db.execute("""
                INSERT INTO quotation_items (quotation_id, product_id, quantity, price)
                VALUES (?, ?, ?, ?)
            """, (quotation_id, item['product_id'], item['quantity'], item['price']))
        
        return {'success': True, 'quotation_id': quotation_id, 'quotation_no': quotation_no}

_quotation_manager = None

def get_quotation_manager():
    global _quotation_manager
    if _quotation_manager is None:
        _quotation_manager = QuotationManager()
    return _quotation_manager
