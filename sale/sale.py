"""
SmartShop POS - Sales Management
বিক্রয় ম্যানেজমেন্ট
"""
import logging
from db import get_db
from utils import generate_invoice_no, get_current_datetime, Messages, validate_amount
try:
    from cloud_sync.sync_engine import get_sync_engine
except ImportError:
    # Fallback if sync_engine not available
    def get_sync_engine():
        class DummySync:
            def sync_sale_inventory(self, *args, **kwargs): pass
            def sync_sale_loyalty(self, *args, **kwargs): pass
            def sync_customer_purchase_history(self, *args, **kwargs): pass
            def sync_sale_report(self, *args, **kwargs): pass
            def sync_payment_transaction(self, *args, **kwargs): pass
            def sync_low_stock_alert(self, *args, **kwargs): pass
            def sync_to_cloud(self, *args, **kwargs): pass
            def sync_backup_trigger(self, *args, **kwargs): pass
        return DummySync()

logger = logging.getLogger(__name__)

class SaleManager:
    def __init__(self):
        self.db = get_db()
        self.sync = get_sync_engine()
    
    def create_sale(self, customer_id, user_id, items, discount=0, tax=0, paid_amount=0, payment_method="cash", notes=""):
        try:
            # Input validation
            if not items or len(items) == 0:
                return {'success': False, 'message': 'বিক্রয়ে কমপক্ষে একটি পণ্য প্রয়োজন'}

            # Validate discount
            if discount:
                discount_validation = validate_amount(discount)
                if discount_validation is not True:
                    return {'success': False, 'message': discount_validation}

            # Validate tax
            if tax:
                tax_validation = validate_amount(tax)
                if tax_validation is not True:
                    return {'success': False, 'message': tax_validation}

            # Validate paid amount
            if paid_amount:
                paid_validation = validate_amount(paid_amount)
                if paid_validation is not True:
                    return {'success': False, 'message': paid_validation}

            # Calculate total
            total_amount = sum(item['total_price'] for item in items)
            total_amount = total_amount - discount + tax
            due_amount = total_amount - paid_amount
            
            # Generate invoice number
            invoice_no = generate_invoice_no()
            
            # Insert sale
            query = """
                INSERT INTO sales (invoice_no, customer_id, user_id, total_amount, discount, tax, paid_amount, due_amount, payment_method, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
            sale_id = self.db.execute(query, (invoice_no, customer_id, user_id, total_amount, discount, tax, paid_amount, due_amount, payment_method, notes, get_current_datetime()))
            
            # Insert sale items and update stock
            for item in items:
                self.db.execute("""
                    INSERT INTO sale_items (sale_id, product_id, quantity, unit_price, total_price, discount)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (sale_id, item['product_id'], item['quantity'], item['unit_price'], item['total_price'], item.get('discount', 0)))
                
                # Update product stock
                self.db.execute("UPDATE products SET stock_quantity = stock_quantity - ? WHERE id = ?", (item['quantity'], item['product_id']))
            
            # Update customer total purchase
            if customer_id:
                self.db.execute("UPDATE customers SET total_purchase = total_purchase + ? WHERE id = ?", (total_amount, customer_id))
            
            # ===== সিঙ্ক অপারেশন =====
            sync_id = f"SALE_{sale_id}"
            
            # স্টক সিঙ্ক
            self.sync.sync_sale_inventory(items, sync_id)
            
            # লয়্যালটি সিঙ্ক
            if customer_id:
                self.sync.sync_sale_loyalty(customer_id, total_amount, sync_id)
                self.sync.sync_customer_purchase_history(customer_id, sale_id, sync_id)
            
            # রিপোর্ট সিঙ্ক
            self.sync.sync_sale_report({
                'total': total_amount,
                'discount': discount,
                'payment_method': payment_method
            }, sync_id)
            
            # পেমেন্ট লগ
            self.sync.sync_payment_transaction({
                'sale_id': sale_id,
                'method': payment_method,
                'amount': paid_amount,
                'transaction_id': invoice_no,
                'status': 'success'
            }, sync_id)
            
            # স্টক চেক এবং এলার্ট
            for item in items:
                self.sync.sync_low_stock_alert(item['product_id'], sync_id)
            
            # ক্লাউড সিঙ্ক
            self.sync.sync_to_cloud('SALE', {
                'sale_id': sale_id,
                'invoice_no': invoice_no,
                'total': total_amount
            }, sync_id)
            
            # ব্যাকআপ ট্রিগার
            self.sync.sync_backup_trigger('SALES_DATA', sync_id)
            
            return {'success': True, 'message': Messages.SUCCESS_SALE, 'invoice_no': invoice_no, 'sale_id': sale_id}
        
        except Exception as e:
            logger.error(f"Failed to create sale: {e}")
            return {'success': False, 'message': Messages.ERROR_SAVE}
    
    def get_sale(self, sale_id):
        sale = self.db.fetch_one("""
            SELECT s.*, c.name as customer_name, u.full_name as user_name
            FROM sales s
            LEFT JOIN customers c ON s.customer_id = c.id
            LEFT JOIN users u ON s.user_id = u.id
            WHERE s.id = ?
        """, (sale_id,))
        
        if sale:
            items = self.db.fetch_all("""
                SELECT si.*, p.name as product_name
                FROM sale_items si
                JOIN products p ON si.product_id = p.id
                WHERE si.sale_id = ?
            """, (sale_id,))
            sale = dict(sale)
            sale['items'] = [dict(item) for item in items]
        
        return sale
    
    def get_all_sales(self, limit=100):
        return self.db.fetch_all("""
            SELECT s.*, c.name as customer_name, u.full_name as user_name
            FROM sales s
            LEFT JOIN customers c ON s.customer_id = c.id
            LEFT JOIN users u ON s.user_id = u.id
            ORDER BY s.created_at DESC
            LIMIT ?
        """, (limit,))
    
    def get_today_sales(self):
        return self.db.fetch_all("""
            SELECT s.*, c.name as customer_name
            FROM sales s
            LEFT JOIN customers c ON s.customer_id = c.id
            WHERE DATE(s.created_at) = DATE('now', 'localtime')
            ORDER BY s.created_at DESC
        """)
    
    def get_sales_summary(self, start_date=None, end_date=None):
        query = "SELECT COUNT(*) as total_sales, SUM(total_amount) as total_amount, SUM(paid_amount) as total_paid, SUM(due_amount) as total_due FROM sales"
        params = []
        
        if start_date and end_date:
            query += " WHERE created_at BETWEEN ? AND ?"
            params = [start_date, end_date]
        
        return self.db.fetch_one(query, params)

sale_manager = SaleManager()
def get_sale_manager():
    return sale_manager
