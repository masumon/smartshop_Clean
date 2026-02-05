"""SmartShop POS - Warranty Management"""
from db import get_db
from datetime import datetime, timedelta

class WarrantyManager:
    def __init__(self):
        self.db = get_db()
    
    def get_all_warranties(self):
        query = """
            SELECT w.*, p.name as product_name, c.name as customer_name
            FROM warranties w
            LEFT JOIN products p ON w.product_id = p.id
            LEFT JOIN customers c ON w.customer_id = c.id
            ORDER BY w.created_at DESC
        """
        return self.db.fetch_all(query)
    
    def create_warranty(self, sale_id, product_id, customer_id, duration_months=12):
        start_date = datetime.now().strftime('%Y-%m-%d')
        end_date = (datetime.now() + timedelta(days=duration_months*30)).strftime('%Y-%m-%d')
        
        query = """
            INSERT INTO warranties (sale_id, product_id, customer_id, start_date, end_date, is_active)
            VALUES (?, ?, ?, ?, ?, 1)
        """
        warranty_id = self.db.execute(query, (sale_id, product_id, customer_id, start_date, end_date))
        return {'success': True, 'warranty_id': warranty_id}

_warranty_manager = None

def get_warranty_manager():
    global _warranty_manager
    if _warranty_manager is None:
        _warranty_manager = WarrantyManager()
    return _warranty_manager
