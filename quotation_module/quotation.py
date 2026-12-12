"""SmartShop POS - Quotation Management (Step 5)

Prices always come from the products table (``sale_price``) -- a price
supplied by the caller is ignored, so a quotation can never be saved
with an invented price. A quotation and all its lines are written in a
single transaction, and the total is Decimal-exact
(``sum(qty * db_price) - discount + tax``, BDT 2dp).

Call shapes: the counter flow passes ``customer_id``/``user_id`` and
items ``{'product_id': ..., 'quantity': ...}``; the desktop
AddQuotationWindow passes ``customer_name``/``customer_phone`` and
items ``{'name': ..., 'quantity': ...}`` (resolved against the product
table here). When no ``user_id`` is given the shop's first active Admin
is recorded as the creator (single-owner counter); without any active
user the creation fails instead of inventing one.

Permission: ``create_quotation`` (Manager/Admin) to create,
``create_sale`` (Cashier/Manager/Admin) to convert. When ``user_id``
is None the gate is skipped -- the legacy desktop path, which runs as
the signed-in user without passing an id yet (Step 11 UI passes the
session user).
"""
import random
import sqlite3
import time
from datetime import date, datetime, timedelta

from core.audit import record_audit
from core.money import quantize_bdt, to_db_money, to_decimal
from db import get_db

_NO_PERMISSION = {'success': False, 'message': 'এই কাজের অনুমতি নেই'}


def _unique_quotation_no():
    """Unique quotation no. (utils.generate_quotation_no is second-
    precision only, so two quotations in one second would collide)."""
    now = datetime.now()
    return (f"QUO-{now.strftime('%Y%m%d%H%M%S%f')}"
            f"{random.randint(0, 9999):04d}")


def _valid_qty(value):
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


class QuotationManager:
    def __init__(self, db=None):
        # Optional db injection (tests / DI); default is the global DB.
        self.db = db if db is not None else get_db()

    # -- helpers -----------------------------------------------------------
    def _allowed(self, user_id, permission):
        if user_id is None:
            return True
        try:
            from auth.permissions import PermissionManager
            return PermissionManager(db=self.db).user_has_permission(
                user_id, permission)
        except Exception:
            return False

    def _default_user_id(self):
        row = self.db.fetch_one(
            "SELECT u.id AS id FROM users u LEFT JOIN roles r"
            " ON u.role_id = r.id WHERE u.is_active = 1"
            " ORDER BY (r.name = 'Admin') DESC, u.id LIMIT 1")
        return row['id'] if row else None

    def _resolve_customer_id(self, customer_id, customer_name, customer_phone):
        """Return (customer_id, create_in_txn: bool, message)."""
        if customer_id is not None:
            row = self.db.fetch_one(
                "SELECT id, is_active FROM customers WHERE id = ?",
                (customer_id,))
            if not row:
                return None, False, 'গ্রাহক পাওয়া যায়নি'
            if not row['is_active']:
                return None, False, 'গ্রাহক নিষ্ক্রিয়'
            return row['id'], False, ''
        if customer_phone:
            row = self.db.fetch_one(
                "SELECT id, is_active FROM customers WHERE phone = ?",
                (customer_phone,))
            if row:
                if not row['is_active']:
                    return None, False, 'গ্রাহক নিষ্ক্রিয়'
                return row['id'], False, ''
            if customer_name and str(customer_name).strip():
                return None, True, ''  # create inside the transaction
            return None, False, 'গ্রাহক পাওয়া যায়নি'
        if customer_name:
            row = self.db.fetch_one(
                "SELECT id FROM customers WHERE name = ? AND is_active = 1"
                " ORDER BY id LIMIT 1", (customer_name,))
            if row:
                return row['id'], False, ''
        return None, False, 'গ্রাহক পাওয়া যায়নি'

    @staticmethod
    def _line_product(item):
        product_id = item.get('product_id')
        name = item.get('name') or item.get('product_name')
        return product_id, name

    # -- reads -------------------------------------------------------------
    def get_quotation(self, quotation_id):
        quotation = self.db.fetch_one(
            "SELECT q.*, c.name AS customer_name FROM quotations q"
            " LEFT JOIN customers c ON q.customer_id = c.id WHERE q.id = ?",
            (quotation_id,))
        if not quotation:
            return None
        result = dict(quotation)
        result['items'] = self.get_quotation_items(quotation_id)
        return result

    def get_quotation_items(self, quotation_id):
        return self.db.fetch_all(
            "SELECT qi.*, p.name AS product_name FROM quotation_items qi"
            " LEFT JOIN products p ON qi.product_id = p.id"
            " WHERE qi.quotation_id = ? ORDER BY qi.id",
            (quotation_id,))

    def get_all_quotations(self, status=None):
        query = """
            SELECT q.*, c.name as customer_name
            FROM quotations q
            LEFT JOIN customers c ON q.customer_id = c.id
        """
        params = []
        if status:
            query += " WHERE q.status = ?"
            params.append(status)
        query += " ORDER BY q.created_at DESC"
        return self.db.fetch_all(query, params)

    # -- create ------------------------------------------------------------
    def create_quotation(self, customer_id=None, user_id=None, items=None,
                         discount=0, tax=0, valid_days=30, notes=None,
                         **kwargs):
        customer_name = kwargs.get('customer_name')
        customer_phone = kwargs.get('customer_phone')
        if items is None:
            items = kwargs.get('items') or []
        if not items:
            return {'success': False,
                    'message': 'কোটেশনে কমপক্ষে একটি পণ্য প্রয়োজন'}
        if not isinstance(valid_days, int) or isinstance(valid_days, bool) \
                or valid_days < 0:
            return {'success': False,
                    'message': 'বৈধতা (দিন) ০ বা তার বেশি হতে হবে'}
        try:
            discount_d = to_decimal(discount)
            tax_d = to_decimal(tax)
        except ValueError:
            return {'success': False, 'message': 'সঠিক ছাড়/ট্যাক্স দিন'}
        if discount_d < 0 or tax_d < 0:
            return {'success': False,
                    'message': 'ছাড়/ট্যাক্স ঋণাত্মক হতে পারে না'}
        for item in items:
            if not isinstance(item, dict) or not _valid_qty(item.get('quantity')):
                return {'success': False,
                        'message': 'প্রতিটি আইটেমে সঠিক পরিমাণ দিন'}
            product_id, name = self._line_product(item)
            if product_id is None and not name:
                return {'success': False,
                        'message': 'প্রতিটি আইটেমে পণ্য প্রয়োজন'}
        if user_id is not None:
            row = self.db.fetch_one(
                "SELECT id, is_active FROM users WHERE id = ?", (user_id,))
            if not row or not row['is_active']:
                return {'success': False, 'message': 'বিক্রেতা পাওয়া যায়নি'}
            if not self._allowed(user_id, 'create_quotation'):
                return _NO_PERMISSION
        else:
            user_id = self._default_user_id()
            if user_id is None:
                return {'success': False,
                        'message': 'কোনো সক্রিয় বিক্রেতা নেই'}

        cust_id, create_customer, message = self._resolve_customer_id(
            customer_id, customer_name, customer_phone)
        if message:
            return {'success': False, 'message': message}

        valid_until = (date.today() + timedelta(days=valid_days)).isoformat()
        last_error = None
        for _attempt in range(5):
            quotation_no = _unique_quotation_no()
            try:
                with self.db.get_cursor() as cursor:
                    if create_customer:
                        cursor.execute(
                            "INSERT INTO customers (name, phone)"
                            " VALUES (?, ?)",
                            (str(customer_name).strip(), customer_phone))
                        cust_id = cursor.lastrowid
                    lines = []  # (product_id, qty, unit_price Decimal, line Decimal)
                    subtotal = to_decimal(0)
                    for item in items:
                        product_id, name = self._line_product(item)
                        if product_id is not None:
                            row = cursor.execute(
                                "SELECT id, sale_price, is_active FROM products"
                                " WHERE id = ?", (product_id,)).fetchone()
                        else:
                            row = cursor.execute(
                                "SELECT id, sale_price, is_active FROM products"
                                " WHERE name = ? AND is_active = 1"
                                " ORDER BY id LIMIT 1", (name,)).fetchone()
                        if row is None:
                            raise _QuotationError(
                                f"পণ্য পাওয়া যায়নি: {name or product_id}")
                        if not row[2]:
                            raise _QuotationError(
                                f"পণ্য নিষ্ক্রিয়: {name or product_id}")
                        unit_price = quantize_bdt(row[1])
                        line_total = quantize_bdt(
                            unit_price * item['quantity'])
                        lines.append((row[0], item['quantity'],
                                      unit_price, line_total))
                        subtotal += line_total
                    subtotal = quantize_bdt(subtotal)
                    if discount_d > subtotal:
                        raise _QuotationError(
                            'ছাড় মোটের চেয়ে বেশি হতে পারে না')
                    total = quantize_bdt(subtotal - discount_d + tax_d)
                    cursor.execute(
                        "INSERT INTO quotations (quotation_no, customer_id,"
                        " user_id, total_amount, discount, tax, valid_until,"
                        " status, notes, converted_to_sale)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, 0)",
                        (quotation_no, cust_id, user_id, to_db_money(total),
                         to_db_money(discount_d), to_db_money(tax_d),
                         valid_until, notes))
                    quotation_id = cursor.lastrowid
                    for product_id, qty, unit_price, line_total in lines:
                        cursor.execute(
                            "INSERT INTO quotation_items (quotation_id,"
                            " product_id, quantity, unit_price, total_price)"
                            " VALUES (?, ?, ?, ?, ?)",
                            (quotation_id, product_id, qty,
                             to_db_money(unit_price), to_db_money(line_total)))
                    record_audit(cursor.connection, user_id,
                                 'quotation.create', 'quotation', quotation_id,
                                 {'quotation_no': quotation_no,
                                  'customer_id': cust_id,
                                  'total_amount': str(total),
                                  'valid_until': valid_until})
                return {'success': True, 'quotation_id': quotation_id,
                        'quotation_no': quotation_no,
                        'total_amount': float(total),
                        'valid_until': valid_until}
            except _QuotationError as exc:
                return {'success': False, 'message': str(exc)}
            except sqlite3.IntegrityError as exc:
                last_error = exc
                if 'quotations.quotation_no' in str(exc) \
                        or 'quotation_no' in str(exc):
                    time.sleep(0.001)
                    continue
                return {'success': False,
                        'message': f'কোটেশন সংরক্ষণ করা যায়নি: {exc}'}
        return {'success': False,
                'message': f'কোটেশন সংরক্ষণ করা যায়নি: {last_error}'}

    # -- convert -----------------------------------------------------------
    def convert_to_sale(self, quotation_id, user_id=None, payment_method='cash',
                        paid_amount=None):
        """Convert a quotation into a sale (see quotation_convert)."""
        from quotation_module.quotation_convert import convert_to_sale
        return convert_to_sale(quotation_id, user_id=user_id, db=self.db,
                               payment_method=payment_method,
                               paid_amount=paid_amount)


class _QuotationError(Exception):
    """Validation failure inside the create transaction (rolls back)."""


_quotation_manager = None

def get_quotation_manager():
    global _quotation_manager
    if _quotation_manager is None:
        _quotation_manager = QuotationManager()
    return _quotation_manager
