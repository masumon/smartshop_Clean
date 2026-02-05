"""SmartShop POS - Product Management"""
from db import get_db
from utils import validate_amount

class ProductManager:
    def __init__(self):
        self.db = get_db()
    
    def get_all_products(self):
        query = "SELECT * FROM products WHERE is_active = 1 ORDER BY name"
        return self.db.fetch_all(query)
    
    def add_product(self, name, price, quantity, category='', barcode='', min_stock=10):
        # Input validation
        if not name or not isinstance(name, str) or len(name.strip()) < 2:
            return {'success': False, 'message': 'পণ্যের নাম অবশ্যই ২ অক্ষরের বেশি হতে হবে'}

        price_validation = validate_amount(price)
        if price_validation is not True:
            return {'success': False, 'message': price_validation}

        if not isinstance(quantity, (int, float)) or quantity < 0:
            return {'success': False, 'message': 'পরিমাণ ০ বা তার চেয়ে বেশি হতে হবে'}

        query = """
            INSERT INTO products (name, sale_price, stock_quantity, category, barcode, low_stock_alert)
            VALUES (?, ?, ?, ?, ?, ?)
        """
        product_id = self.db.execute(query, (name, price, quantity, category, barcode, min_stock))
        return {'success': True, 'product_id': product_id}

    def create_product(self, **kwargs):
        """Create product with full field support"""
        try:
            # Input validation
            name = kwargs.get('name')
            if not name or not isinstance(name, str) or len(name.strip()) < 2:
                return {'success': False, 'message': 'পণ্যের নাম অবশ্যই ২ অক্ষরের বেশি হতে হবে'}

            sale_price = kwargs.get('sale_price')
            price_validation = validate_amount(sale_price)
            if price_validation is not True:
                return {'success': False, 'message': price_validation}

            purchase_price = kwargs.get('purchase_price', 0)
            if purchase_price and purchase_price > 0:
                purchase_validation = validate_amount(purchase_price)
                if purchase_validation is not True:
                    return {'success': False, 'message': purchase_validation}

            stock_quantity = kwargs.get('stock_quantity', 0)
            if not isinstance(stock_quantity, (int, float)) or stock_quantity < 0:
                return {'success': False, 'message': 'স্টক পরিমাণ ০ বা তার চেয়ে বেশি হতে হবে'}

            # Handle barcode - set to None if empty
            barcode = kwargs.get('barcode', None)
            if barcode == '' or not barcode:
                barcode = None

            query = """
                INSERT INTO products (
                    barcode, name, category, brand, unit,
                    purchase_price, sale_price, stock_quantity,
                    low_stock_alert, description, warranty_days, is_active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """
            product_id = self.db.execute(query, (
                barcode,
                name,
                kwargs.get('category', ''),
                kwargs.get('brand', ''),
                kwargs.get('unit', 'pcs'),
                purchase_price,
                sale_price,
                stock_quantity,
                kwargs.get('low_stock_alert', 10),
                kwargs.get('description', ''),
                kwargs.get('warranty_days', 0),
                kwargs.get('is_active', 1)
            ))
            return {'success': True, 'product_id': product_id}
        except Exception as e:
            return {'success': False, 'message': f'পণ্য যোগ করা যায়নি: {str(e)}'}

    def get_low_stock_products(self, threshold=10):
        query = "SELECT * FROM products WHERE stock_quantity <= ? AND is_active = 1"
        return self.db.fetch_all(query, (threshold,))
    
    def update_stock(self, product_id, quantity_change):
        self.db.execute(
            "UPDATE products SET stock_quantity = stock_quantity + ? WHERE id = ?",
            (quantity_change, product_id)
        )

    def get_product_by_id(self, product_id):
        """Get product by ID"""
        query = "SELECT * FROM products WHERE id = ?"
        return self.db.fetch_one(query, (product_id,))

    def get_product_by_barcode(self, barcode):
        """Get product by barcode"""
        query = "SELECT * FROM products WHERE barcode = ? AND is_active = 1"
        return self.db.fetch_one(query, (barcode,))

    def search_products(self, search_term):
        """Search products by name or barcode"""
        query = """
            SELECT * FROM products
            WHERE (name LIKE ? OR barcode LIKE ?) AND is_active = 1
            ORDER BY name
        """
        search = f"%{search_term}%"
        return self.db.fetch_all(query, (search, search))

    def update_product(self, product_id, **kwargs):
        """Update product information"""
        # Input validation for name if provided
        if 'name' in kwargs and kwargs['name']:
            if len(kwargs['name'].strip()) < 2:
                return {'success': False, 'message': 'পণ্যের নাম অবশ্যই ২ অক্ষরের বেশি হতে হবে'}

        # Input validation for prices if provided
        if 'sale_price' in kwargs and kwargs['sale_price']:
            price_validation = validate_amount(kwargs['sale_price'])
            if price_validation is not True:
                return {'success': False, 'message': price_validation}

        if 'purchase_price' in kwargs and kwargs['purchase_price']:
            price_validation = validate_amount(kwargs['purchase_price'])
            if price_validation is not True:
                return {'success': False, 'message': price_validation}

        fields = []
        values = []

        for key, value in kwargs.items():
            if value is not None:
                fields.append(f"{key} = ?")
                values.append(value)

        if not fields:
            return {'success': False, 'message': 'No fields to update'}

        values.append(product_id)
        query = f"UPDATE products SET {', '.join(fields)} WHERE id = ?"
        self.db.execute(query, tuple(values))
        return {'success': True}

    def delete_product(self, product_id):
        """Soft delete product (set is_active = 0)"""
        self.db.execute("UPDATE products SET is_active = 0 WHERE id = ?", (product_id,))
        return {'success': True}

_product_manager = None

def get_product_manager():
    global _product_manager
    if _product_manager is None:
        _product_manager = ProductManager()
    return _product_manager
