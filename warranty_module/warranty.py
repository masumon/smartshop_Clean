"""SmartShop POS - Warranty Management (Step 5)

Warranties live in ``warranties`` (``warranty_no``, ``warranty_start`` /
``warranty_end`` dates, ``status``) -- the old code wrote to
``start_date`` / ``end_date`` / ``is_active`` columns that do not exist,
so creating one always failed. ``get_all_warranties`` still exposes
``start_date`` / ``end_date`` / ``is_active`` keys for the desktop list
window.

Expiry: a warranty lasts ``warranty_days`` days from its start date
(calendar months when ``duration_months`` is given). Duration priority:
explicit ``warranty_days`` > explicit ``duration_months`` > the
product's ``warranty_days`` > 365 days. A warranty is created from a
sale (the sale must contain the product); one active warranty per
sale+product. Claims are handled in warranty_claims.py and only on an
active, unexpired warranty.
"""
import calendar
import random
import sqlite3
import time
from datetime import date, datetime, timedelta

from core.audit import record_audit
from db import get_db

_NO_PERMISSION = {'success': False, 'message': 'এই কাজের অনুমতি নেই'}


def _unique_warranty_no():
    """Unique warranty no. (utils.generate_warranty_no is second-precision
    only, so two warranties in one second would collide)."""
    now = datetime.now()
    return (f"WAR-{now.strftime('%Y%m%d%H%M%S%f')}"
            f"{random.randint(0, 9999):04d}")


def _add_months(start, months):
    """Calendar-month addition (31 Jan + 1 month = 28/29 Feb)."""
    month = start.month - 1 + months
    year = start.year + month // 12
    month = month % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _parse_date(value):
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


class WarrantyManager:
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

    @staticmethod
    def _audit(cursor, user_id, action, warranty_id, details):
        record_audit(cursor.connection, user_id, action, "warranty",
                     warranty_id, details)

    @staticmethod
    def is_expired(warranty):
        """True when the warranty ended or is void/expired."""
        if not warranty:
            return True
        if warranty.get('status') in ('expired', 'void'):
            return True
        end = warranty.get('warranty_end')
        if not end:
            return False
        try:
            return _parse_date(end) < date.today()
        except ValueError:
            return False

    @staticmethod
    def days_remaining(warranty):
        """Full days left (0 when expired)."""
        if not warranty or WarrantyManager.is_expired(warranty):
            return 0
        try:
            return (_parse_date(warranty['warranty_end']) - date.today()).days
        except ValueError:
            return 0

    # -- reads -------------------------------------------------------------
    def get_warranty(self, warranty_id):
        row = self.db.fetch_one(
            "SELECT w.*, p.name as product_name, c.name as customer_name,"
            " s.invoice_no as invoice_no FROM warranties w"
            " LEFT JOIN products p ON w.product_id = p.id"
            " LEFT JOIN customers c ON w.customer_id = c.id"
            " LEFT JOIN sales s ON w.sale_id = s.id WHERE w.id = ?",
            (warranty_id,))
        if not row:
            return None
        result = dict(row)
        result['is_expired'] = self.is_expired(result)
        result['days_remaining'] = self.days_remaining(result)
        return result

    def get_all_warranties(self, status=None):
        query = """
            SELECT w.*, p.name as product_name, c.name as customer_name
            FROM warranties w
            LEFT JOIN products p ON w.product_id = p.id
            LEFT JOIN customers c ON w.customer_id = c.id
        """
        params = []
        if status:
            query += " WHERE w.status = ?"
            params.append(status)
        query += " ORDER BY w.created_at DESC"
        rows = []
        today = date.today().isoformat()
        for row in self.db.fetch_all(query, params):
            result = dict(row)
            # Compat keys for the desktop list window (old column names).
            result['start_date'] = result.get('warranty_start')
            result['end_date'] = result.get('warranty_end')
            result['is_active'] = 1 if (
                result.get('status') == 'active'
                and (not result.get('warranty_end')
                     or str(result['warranty_end']) >= today)) else 0
            rows.append(result)
        return rows

    def get_expiring_warranties(self, days=30):
        """Active warranties ending within ``days`` days (incl. expired)."""
        end = (date.today() + timedelta(days=days)).isoformat()
        return self.db.fetch_all(
            "SELECT w.*, p.name as product_name, c.name as customer_name"
            " FROM warranties w"
            " LEFT JOIN products p ON w.product_id = p.id"
            " LEFT JOIN customers c ON w.customer_id = c.id"
            " WHERE w.status = 'active' AND w.warranty_end <= ?"
            " ORDER BY w.warranty_end",
            (end,))

    # -- create ------------------------------------------------------------
    def create_warranty(self, sale_id=None, product_id=None, customer_id=None,
                        duration_months=None, warranty_days=None,
                        user_id=None, start_date=None):
        """Create a warranty from a sale.

        The sale must exist and contain the product. One active warranty
        per sale+product. ``start_date`` is a ``YYYY-MM-DD`` date (today
        by default); tests pass an explicit start to control expiry.
        """
        if not self._allowed(user_id, 'create_warranty'):
            return _NO_PERMISSION
        if product_id is None or customer_id is None:
            return {'success': False,
                    'message': 'পণ্য ও গ্রাহক প্রয়োজন'}
        product = self.db.fetch_one(
            "SELECT id, warranty_days, is_active FROM products WHERE id = ?",
            (product_id,))
        if not product:
            return {'success': False, 'message': 'পণ্য পাওয়া যায়নি'}
        if not product['is_active']:
            return {'success': False, 'message': 'পণ্য নিষ্ক্রিয়'}
        customer = self.db.fetch_one(
            "SELECT id, is_active FROM customers WHERE id = ?",
            (customer_id,))
        if not customer:
            return {'success': False, 'message': 'গ্রাহক পাওয়া যায়নি'}
        if not customer['is_active']:
            return {'success': False, 'message': 'গ্রাহক নিষ্ক্রিয়'}
        if sale_id is not None:
            sale = self.db.fetch_one(
                "SELECT id FROM sales WHERE id = ?", (sale_id,))
            if not sale:
                return {'success': False, 'message': 'বিক্রয় পাওয়া যায়নি'}
            line = self.db.fetch_one(
                "SELECT id FROM sale_items WHERE sale_id = ?"
                " AND product_id = ?", (sale_id, product_id))
            if not line:
                return {'success': False,
                        'message': 'এই বিক্রয়ে এই পণ্যটি নেই'}
            existing = self.db.fetch_one(
                "SELECT id FROM warranties WHERE sale_id = ?"
                " AND product_id = ? AND status = 'active'",
                (sale_id, product_id))
            if existing:
                return {'success': False,
                        'message': 'এই বিক্রয়ের এই পণ্যের ওয়ারেন্টি আছে'}
        try:
            start = _parse_date(start_date) if start_date else date.today()
        except ValueError:
            return {'success': False, 'message': 'সঠিক শুরুর তারিখ দিন'}
        if warranty_days is not None:
            if not isinstance(warranty_days, int) \
                    or isinstance(warranty_days, bool) or warranty_days <= 0:
                return {'success': False,
                        'message': 'ওয়ারেন্টি দিন ১ বা তার বেশি হতে হবে'}
            end = start + timedelta(days=warranty_days)
            days = warranty_days
        elif duration_months is not None:
            if not isinstance(duration_months, int) \
                    or isinstance(duration_months, bool) \
                    or duration_months <= 0:
                return {'success': False,
                        'message': 'ওয়ারেন্টি মাস ১ বা তার বেশি হতে হবে'}
            end = _add_months(start, duration_months)
            days = (end - start).days
        elif (product.get('warranty_days') or 0) > 0:
            days = int(product['warranty_days'])
            end = start + timedelta(days=days)
        else:
            days = 365
            end = start + timedelta(days=days)

        last_error = None
        for _attempt in range(5):
            warranty_no = _unique_warranty_no()
            try:
                with self.db.get_cursor() as cursor:
                    cursor.execute(
                        "INSERT INTO warranties (warranty_no, sale_id,"
                        " product_id, customer_id, warranty_start,"
                        " warranty_end, status)"
                        " VALUES (?, ?, ?, ?, ?, ?, 'active')",
                        (warranty_no, sale_id, product_id, customer_id,
                         start.isoformat(), end.isoformat()))
                    warranty_id = cursor.lastrowid
                    self._audit(cursor, user_id, 'warranty.create',
                                warranty_id,
                                {'warranty_no': warranty_no,
                                 'sale_id': sale_id,
                                 'product_id': product_id,
                                 'customer_id': customer_id,
                                 'warranty_days': days,
                                 'warranty_end': end.isoformat()})
                return {'success': True, 'warranty_id': warranty_id,
                        'warranty_no': warranty_no,
                        'warranty_start': start.isoformat(),
                        'warranty_end': end.isoformat(),
                        'warranty_days': days}
            except sqlite3.IntegrityError as exc:
                last_error = exc
                if 'warranties.warranty_no' in str(exc) \
                        or 'warranty_no' in str(exc):
                    time.sleep(0.001)
                    continue
                return {'success': False,
                        'message': f'ওয়ারেন্টি তৈরি করা যায়নি: {exc}'}
        return {'success': False,
                'message': f'ওয়ারেন্টি তৈরি করা যায়নি: {last_error}'}

    def void_warranty(self, warranty_id, user_id=None):
        """Void a warranty (e.g. misuse); claims on it then fail."""
        if not self._allowed(user_id, 'update_warranty'):
            return _NO_PERMISSION
        with self.db.get_cursor() as cursor:
            cursor.execute(
                "UPDATE warranties SET status = 'void' WHERE id = ?"
                " AND status = 'active'", (warranty_id,))
            if cursor.rowcount != 1:
                return {'success': False,
                        'message': 'সক্রিয় ওয়ারেন্টি পাওয়া যায়নি'}
            self._audit(cursor, user_id, 'warranty.void', warranty_id, {})
        return {'success': True}


_warranty_manager = None

def get_warranty_manager():
    global _warranty_manager
    if _warranty_manager is None:
        _warranty_manager = WarrantyManager()
    return _warranty_manager
