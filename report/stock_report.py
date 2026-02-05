"""SmartShop POS - Stock Report"""
from db import get_db

class StockReport:
    def __init__(self):
        self.db = get_db()
    
    def get_current_stock(self):
        """Get all current stock items"""
        query = "SELECT * FROM products WHERE is_active = 1 ORDER BY name"
        return self.db.fetch_all(query)
    
    def get_low_stock_items(self, threshold=10):
        """Get items with low stock"""
        query = "SELECT * FROM products WHERE stock_quantity <= ? AND is_active = 1 ORDER BY stock_quantity"
        return self.db.fetch_all(query, (threshold,))
    
    def get_out_of_stock_items(self):
        """Get out of stock items"""
        query = "SELECT * FROM products WHERE stock_quantity = 0 AND is_active = 1 ORDER BY name"
        return self.db.fetch_all(query)
    
    def get_stock_summary(self):
        """Get stock summary statistics"""
        query = """
            SELECT 
                COUNT(*) as total_products,
                SUM(stock_quantity) as total_stock_value,
                COUNT(CASE WHEN stock_quantity = 0 THEN 1 END) as out_of_stock,
                COUNT(CASE WHEN stock_quantity <= 10 THEN 1 END) as low_stock
            FROM products
            WHERE is_active = 1
        """
        result = self.db.fetch_one(query)
        return result if result else {
            'total_products': 0,
            'total_stock_value': 0,
            'out_of_stock': 0,
            'low_stock': 0
        }
    
    def get_stock_value_report(self):
        """Get inventory value report"""
        query = """
            SELECT 
                id, name, barcode, stock_quantity, sale_price,
                (stock_quantity * sale_price) as stock_value
            FROM products
            WHERE is_active = 1
            ORDER BY stock_value DESC
        """
        return self.db.fetch_all(query)
