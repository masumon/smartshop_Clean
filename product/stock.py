"""SmartShop POS - Stock Management"""
from db import get_db
from utils import get_current_datetime

class StockManager:
    def __init__(self):
        self.db = get_db()
    
    def add_stock(self, product_id, quantity, cost_price, supplier=""):
        self.db.execute("""
            INSERT INTO stock_transactions (product_id, quantity, cost_price, supplier, transaction_date)
            VALUES (?, ?, ?, ?, ?)
        """, (product_id, quantity, cost_price, supplier, get_current_datetime()))
        
        self.db.execute("UPDATE products SET stock_quantity = stock_quantity + ? WHERE id = ?", (quantity, product_id))
        return {'success': True}
    
    def get_stock_history(self, product_id):
        self.db.execute("""CREATE TABLE IF NOT EXISTS stock_transactions (
            id INTEGER PRIMARY KEY, product_id INTEGER, quantity INTEGER, cost_price REAL,
            supplier TEXT, transaction_date TEXT)""")
        return self.db.fetch_all("SELECT * FROM stock_transactions WHERE product_id = ? ORDER BY transaction_date DESC", (product_id,))

stock_manager = StockManager()
