"""SmartShop POS - Product Management

Step 5: barcodes are unique and looked up whitespace-normalised; empty /
whitespace barcodes mean "no barcode" (stored NULL, never ''). Stock
changes go through the atomic stock-movements ledger (see product.stock)
so stock can never go negative. Low stock is per-product
(``low_stock_alert``), not one fixed number. Mutations are
permission-gated per the Step 4 matrix when a ``user_id`` actor is given;
``user_id=None`` keeps the legacy unattributed path.
"""
import sqlite3

from db import get_db
from utils import validate_amount

DUPLICATE_BARCODE_MESSAGE = 'এই বারকোড দিয়ে ইতিমধ্যে একটি পণ্য আছে'
_MSG_NO_PERMISSION = 'এই কাজের অনুমতি নেই'


class ProductManager:
    def __init__(self, db=None, permission_manager=None):
        # ``db`` is injectable for tests and then stays pinned. When it
        # is not injected, resolve ``get_db()`` on each access instead
        # of caching it here: the module singleton outlives any one
        # DatabaseManager (tests swap in per-test temp DBs and delete
        # them; restore closes the live one), and a cached instance
        # whose directory is gone fails every later query with
        # 'unable to open database file' — e.g. the sales window's
        # post-sale product reload after a successful sale.
        self._db = db
        self._permission_manager = permission_manager

    @property
    def db(self):
        return self._db if self._db is not None else get_db()

    @db.setter
    def db(self, value):
        self._db = value

    def _require_permission(self, user_id, permission):
        """Return an error dict when the user may not do this, else None.

        ``user_id=None`` is the legacy unattributed path: allowed, so
        older callers that do not pass an actor keep working.
        """
        if user_id is None:
            return None
        if self._permission_manager is not None:
            allowed = self._permission_manager.user_has_permission(
                user_id, permission)
        else:
            from auth.permissions import PermissionManager
            allowed = PermissionManager(
                db=self.db).user_has_permission(user_id, permission)
        if not allowed:
            return {'success': False, 'message': _MSG_NO_PERMISSION}
        return None

    @staticmethod
    def _normalize_barcode(barcode):
        """Empty/whitespace barcode means "no barcode" -> NULL.

        products.barcode is UNIQUE; storing '' would make a second
        no-barcode product collide, while NULLs never collide in SQLite.
        """
        if barcode is None:
            return None
        if isinstance(barcode, str):
            barcode = barcode.strip()
            return barcode or None
        return barcode

    @staticmethod
    def _is_duplicate_barcode_error(exc):
        text = str(exc).lower()
        return 'barcode' in text or 'unique' in text

    def get_all_products(self):
        query = "SELECT * FROM products WHERE is_active = 1 ORDER BY name"
        return self.db.fetch_all(query)
    
    def add_product(self, name, price, quantity, category='', barcode='',
                    min_stock=10, user_id=None):
        denied = self._require_permission(user_id, 'create_product')
        if denied:
            return denied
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
        try:
            product_id = self.db.execute(
                query,
                (name, price, quantity, category,
                 self._normalize_barcode(barcode), min_stock),
            )
        except sqlite3.IntegrityError as e:
            if self._is_duplicate_barcode_error(e):
                return {'success': False, 'message': DUPLICATE_BARCODE_MESSAGE}
            return {'success': False, 'message': f'পণ্য যোগ করা যায়নি: {e}'}
        return {'success': True, 'product_id': product_id}

    def create_product(self, **kwargs):
        """Create product with full field support"""
        user_id = kwargs.pop('user_id', None)
        denied = self._require_permission(user_id, 'create_product')
        if denied:
            return denied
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

            # Handle barcode - empty/whitespace means no barcode (NULL)
            barcode = self._normalize_barcode(kwargs.get('barcode', None))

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
        except sqlite3.IntegrityError as e:
            if self._is_duplicate_barcode_error(e):
                return {'success': False, 'message': DUPLICATE_BARCODE_MESSAGE}
            return {'success': False, 'message': f'পণ্য যোগ করা যায়নি: {str(e)}'}
        except Exception as e:
            return {'success': False, 'message': f'পণ্য যোগ করা যায়নি: {str(e)}'}

    def get_low_stock_products(self, threshold=None):
        """Products at or below their low-stock level.

        With no ``threshold`` the product's own ``low_stock_alert`` is
        used (per-product). A ``threshold`` argument keeps the old
        fixed-threshold behaviour for existing callers.
        """
        if threshold is None:
            query = ("SELECT * FROM products WHERE stock_quantity"
                     " <= low_stock_alert AND is_active = 1"
                     " ORDER BY stock_quantity ASC, name")
            return self.db.fetch_all(query)
        query = ("SELECT * FROM products WHERE stock_quantity <= ?"
                 " AND is_active = 1 ORDER BY stock_quantity ASC, name")
        return self.db.fetch_all(query, (threshold,))

    def update_stock(self, product_id, quantity_change, reason="",
                     reference=None, user_id=None):
        """Signed stock change through the atomic movements ledger.

        Delegates to ``StockManager.record_movement`` ('adjustment') so
        the movement row, the stock update and the audit row land in one
        transaction and stock can never go negative. Returns the
        movement result dict (``success`` / ``stock_before`` /
        ``stock_after`` / ``message``).
        """
        from product.stock import StockManager
        manager = StockManager(db=self.db,
                               permission_manager=self._permission_manager)
        return manager.adjust_stock(
            product_id, quantity_change, reason=reason,
            reference=reference, user_id=user_id)

    def get_product_by_id(self, product_id):
        """Get product by ID"""
        query = "SELECT * FROM products WHERE id = ?"
        return self.db.fetch_one(query, (product_id,))

    def get_product_by_barcode(self, barcode):
        """Get product by barcode (lookup normalises whitespace).

        A blank/whitespace barcode means "no barcode": no product can
        ever match it, so None is returned without querying.
        """
        barcode = self._normalize_barcode(barcode)
        if barcode is None:
            return None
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
        user_id = kwargs.pop('user_id', None)
        denied = self._require_permission(user_id, 'update_product')
        if denied:
            return denied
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

        # Whitelist: only real products columns may be updated. (An open
        # kwargs loop used to let any key become a SET clause.)
        allowed_fields = {
            'barcode', 'name', 'category', 'brand', 'unit',
            'purchase_price', 'sale_price', 'stock_quantity',
            'low_stock_alert', 'description', 'warranty_days', 'is_active',
        }
        fields = []
        values = []

        for key, value in kwargs.items():
            if key not in allowed_fields:
                continue
            if key == 'barcode':
                # Empty barcode clears it to NULL (never store ''), and
                # clearing must be applied even though the value is None.
                fields.append("barcode = ?")
                values.append(self._normalize_barcode(value))
            elif value is not None:
                fields.append(f"{key} = ?")
                values.append(value)

        if not fields:
            return {'success': False, 'message': 'No fields to update'}

        values.append(product_id)
        query = f"UPDATE products SET {', '.join(fields)} WHERE id = ?"
        try:
            self.db.execute(query, tuple(values))
        except sqlite3.IntegrityError as e:
            if self._is_duplicate_barcode_error(e):
                return {'success': False, 'message': DUPLICATE_BARCODE_MESSAGE}
            return {'success': False, 'message': f'পণ্য হালনাগাদ করা যায়নি: {e}'}
        return {'success': True}

    def delete_product(self, product_id, user_id=None):
        """Soft delete product (set is_active = 0)"""
        denied = self._require_permission(user_id, 'delete_product')
        if denied:
            return denied
        self.db.execute("UPDATE products SET is_active = 0 WHERE id = ?", (product_id,))
        return {'success': True}

_product_manager = None

def get_product_manager(db=None):
    global _product_manager
    if _product_manager is None:
        _product_manager = ProductManager(db=db)
    return _product_manager
