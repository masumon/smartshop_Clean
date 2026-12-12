"""Convert Quotation to Sale (Step 5)

Atomic by design: the sale, its lines, the stock decrement, the
customer's total_purchase, the loyalty earn and the quotation's
converted flag are all written in ONE transaction. If any step fails
-- expired quotation, insufficient stock, a missing product -- the
whole conversion rolls back and the quotation stays convertible.

Once-only: the quotation is claimed inside the transaction with a
conditional UPDATE (``converted_to_sale = 0``). A second conversion
matches no row, raises, and rolls back, so even two concurrent calls
can produce only one sale. The created sale id is stored in
``quotations.converted_sale_id``.

The sale rows are written directly here instead of going through
``sale.SaleManager.create_sale``: that path commits each statement
separately and decrements stock without checking it, so it cannot give
the atomicity or the stock guard this conversion promises. Sales core
itself is untouched (Step 5 scope); the mirrored columns are the same
ones SaleManager writes (invoice_no, totals, payment, due).

Loyalty: 1 point per ৳100 of the sale total (points_engine), earned in
the same transaction when the quotation has a customer.
"""
import random
import sqlite3
import time
from datetime import date

from core.audit import record_audit
from core.money import quantize_bdt, to_db_money, to_decimal
from db import get_db
from loyalty_module.points_engine import earn_points_for_amount


def _unique_invoice_no():
    """Unique invoice no. (utils.generate_invoice_no is second-precision
    only, so two sales in one second would collide)."""
    from datetime import datetime
    now = datetime.now()
    return (f"INV-{now.strftime('%Y%m%d%H%M%S%f')}"
            f"{random.randint(0, 9999):04d}")


class _ConvertError(Exception):
    """Conversion failure inside the transaction (rolls everything back)."""


def convert_to_sale(quotation_id, user_id=None, db=None,
                    payment_method='cash', paid_amount=None):
    """Convert an open, unexpired quotation into a sale.

    ``user_id`` gates on ``create_sale`` when given (legacy callers pass
    none). Returns ``{'success': True, 'sale_id', 'invoice_no',
    'total_amount', 'points_earned'}`` or ``{'success': False,
    'message'}``.
    """
    db = db if db is not None else get_db()
    if user_id is not None:
        try:
            from auth.permissions import PermissionManager
            if not PermissionManager(db=db).user_has_permission(
                    user_id, 'create_sale'):
                return {'success': False, 'message': 'এই কাজের অনুমতি নেই'}
        except Exception:
            return {'success': False, 'message': 'এই কাজের অনুমতি নেই'}

    quotation = db.fetch_one(
        "SELECT * FROM quotations WHERE id = ?", (quotation_id,))
    if not quotation:
        return {'success': False, 'message': 'কোটেশন পাওয়া যায়নি'}
    if quotation.get('converted_to_sale') or quotation.get('status') == 'converted':
        return {'success': False, 'message': 'কোটেশন ইতিমধ্যে বিক্রয়ে রূপান্তর হয়েছে'}
    valid_until = quotation.get('valid_until')
    if valid_until and str(valid_until) < date.today().isoformat():
        return {'success': False, 'message': 'কোটেশনের মেয়াদ শেষ হয়েছে'}
    items = db.fetch_all(
        "SELECT * FROM quotation_items WHERE quotation_id = ? ORDER BY id",
        (quotation_id,))
    if not items:
        return {'success': False, 'message': 'কোটেশনে কোনো আইটেম নেই'}

    subtotal = quantize_bdt(sum(
        (to_decimal(item['total_price']) for item in items), to_decimal(0)))
    total = quantize_bdt(subtotal - to_decimal(quotation.get('discount') or 0)
                         + to_decimal(quotation.get('tax') or 0))
    if paid_amount is None:
        paid = total
    else:
        try:
            paid = quantize_bdt(paid_amount)
        except ValueError:
            return {'success': False, 'message': 'সঠিক পরিশোধের পরিমাণ দিন'}
        if paid < 0 or paid > total:
            return {'success': False,
                    'message': 'পরিশোধের পরিমাণ মোটের মধ্যে হতে হবে'}
    due = quantize_bdt(total - paid)

    actor_id = user_id if user_id is not None else quotation.get('user_id')
    last_error = None
    for _attempt in range(5):
        invoice_no = _unique_invoice_no()
        try:
            with db.get_cursor() as cursor:
                cursor.execute(
                    "INSERT INTO sales (invoice_no, customer_id, user_id,"
                    " total_amount, discount, tax, paid_amount, due_amount,"
                    " payment_method, status, notes, created_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'completed', ?,"
                    " datetime('now', 'localtime'))",
                    (invoice_no, quotation.get('customer_id'), actor_id,
                     to_db_money(total),
                     to_db_money(quotation.get('discount') or 0),
                     to_db_money(quotation.get('tax') or 0),
                     to_db_money(paid), to_db_money(due),
                     payment_method,
                     f"Quotation {quotation.get('quotation_no')}"))
                sale_id = cursor.lastrowid
                for item in items:
                    # Stock guard: the decrement only matches when enough
                    # stock is left, so stock can never go negative here.
                    cursor.execute(
                        "UPDATE products SET stock_quantity ="
                        " stock_quantity - ? WHERE id = ? AND is_active = 1"
                        " AND stock_quantity >= ?",
                        (item['quantity'], item['product_id'],
                         item['quantity']))
                    if cursor.rowcount != 1:
                        raise _ConvertError(
                            'স্টক পর্যাপ্ত নয় (পণ্য ID'
                            f" {item['product_id']})")
                    cursor.execute(
                        "INSERT INTO sale_items (sale_id, product_id,"
                        " quantity, unit_price, total_price, discount)"
                        " VALUES (?, ?, ?, ?, ?, 0)",
                        (sale_id, item['product_id'], item['quantity'],
                         to_db_money(item['unit_price']),
                         to_db_money(item['total_price'])))
                # Claim the quotation exactly once; a second conversion
                # matches no row and the whole transaction rolls back.
                cursor.execute(
                    "UPDATE quotations SET converted_to_sale = 1,"
                    " status = 'converted', converted_sale_id = ?"
                    " WHERE id = ? AND converted_to_sale = 0"
                    " AND status != 'converted'",
                    (sale_id, quotation_id))
                if cursor.rowcount != 1:
                    raise _ConvertError(
                        'কোটেশন ইতিমধ্যে বিক্রয়ে রূপান্তর হয়েছে')
                if quotation.get('customer_id'):
                    cursor.execute(
                        "UPDATE customers SET total_purchase ="
                        " COALESCE(total_purchase, 0) + ? WHERE id = ?",
                        (to_db_money(total), quotation['customer_id']))
                    points = earn_points_for_amount(total)
                    if points > 0:
                        cursor.execute(
                            "UPDATE customers SET loyalty_points ="
                            " COALESCE(loyalty_points, 0) + ? WHERE id = ?",
                            (points, quotation['customer_id']))
                        cursor.execute(
                            "INSERT INTO loyalty_transactions (customer_id,"
                            " points, transaction_type, description)"
                            " VALUES (?, ?, 'earn', ?)",
                            (quotation['customer_id'], points,
                             f"Sale {invoice_no} (quotation"
                             f" {quotation.get('quotation_no')})"))
                else:
                    points = 0
                record_audit(cursor.connection, actor_id,
                             'quotation.convert', 'quotation', quotation_id,
                             {'quotation_no': quotation.get('quotation_no'),
                              'sale_id': sale_id, 'invoice_no': invoice_no,
                              'total_amount': str(total),
                              'points_earned': points})
            return {'success': True, 'sale_id': sale_id,
                    'invoice_no': invoice_no, 'total_amount': float(total),
                    'points_earned': points}
        except _ConvertError as exc:
            return {'success': False, 'message': str(exc)}
        except sqlite3.IntegrityError as exc:
            last_error = exc
            if 'sales.invoice_no' in str(exc) or 'invoice_no' in str(exc):
                time.sleep(0.001)
                continue
            return {'success': False,
                    'message': f'রূপান্তর করা যায়নি: {exc}'}
    return {'success': False,
            'message': f'রূপান্তর করা যায়নি: {last_error}'}
