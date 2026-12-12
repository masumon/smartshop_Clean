"""
SmartShop POS - Sales Management
বিক্রয় ম্যানেজমেন্ট

Step 5 — sales are REAL and safe:

* One DB transaction per sale (sale + items + stock + payments + loyalty
  + audit): all-or-nothing via ``DatabaseManager.get_cursor()``. Any
  failure rolls everything back; nothing is ever half-saved.
* Prices/totals are derived from the DB product prices. Client-supplied
  ``unit_price``/``total_price`` are ignored — a tampered cart total can
  never undercharge the shop.
* Stock is checked before the sale AND guarded by a conditional update
  (``stock_quantity >= ?``), so two concurrent sales cannot drive stock
  negative.
* Invoice numbers are unique: timestamp + random suffix (see
  ``utils.generate_invoice_no``) plus a retry on the UNIQUE constraint,
  so same-second / concurrent sales never collide.
* Returns restore stock, adjust totals/paid/due, reverse loyalty points
  and write an audit row — in the same transaction as the return.
* Every sale line writes a ``stock_movements`` ledger row (negative qty,
  type 'sale'; returns write a positive 'return' row) in the same
  transaction as the stock change, so the ledger always matches stock.
* Due (বাকি) is a first-class result of every sale; later payments are
  recorded against the same sale/customer and can never exceed the due.
* Permission checks: ``create_sale`` to sell / record a payment,
  ``manage_refund`` to return. Viewer (read-only) is refused.
* Offline-first local SQLite: no network call happens inside the sale
  transaction. Cloud sync runs only after the commit, best-effort, and a
  sync failure can never fail or undo a committed sale.
"""
import logging
import sqlite3

from core.audit import record_audit
from core.money import quantize_bdt, to_db_money, to_decimal
from db import get_db
from utils import generate_invoice_no, get_current_datetime, Messages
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

# Loyalty rule (Step 5): 1 point per ৳100 of sale total, whole points only.
# No earn rate existed in the code before; this is the documented rule the
# POS now applies, and returns reverse it by the same rule.
LOYALTY_POINTS_PER_BDT = 100

# Payment methods the POS accepts. 'due' means the whole sale is on credit
# (বাকি); it is recorded like any other method, with due_amount = total.
PAYMENT_METHODS = (
    "cash", "card", "mobile_banking", "bank_transfer", "cheque", "due",
)

# How many fresh invoice numbers to try before giving up on a UNIQUE
# collision (effectively unreachable: 6 random digits per invoice).
MAX_INVOICE_ATTEMPTS = 5

_UNSET = object()


class _SaleError(Exception):
    """A sale/return/payment was rejected; message is safe to show."""


class SaleManager:
    def __init__(self, db=None, permission_manager=None, sync=_UNSET):
        # All three are injectable for tests. Defaults resolve lazily so
        # importing this module never opens the real shop database.
        self._db = db
        self._permission_manager = permission_manager
        self._sync = sync

    @property
    def db(self):
        if self._db is None:
            self._db = get_db()
        return self._db

    @property
    def sync(self):
        # None means "no sync" (tests / offline-only use); the _UNSET
        # default resolves to the real sync engine once, on first use.
        if self._sync is _UNSET:
            self._sync = get_sync_engine()
        return self._sync

    # -- permissions -------------------------------------------------------
    def _require_permission(self, user_id, permission):
        """Return an error dict when the user may not do this, else None.

        A fresh PermissionManager is built per check so role rows seeded
        after startup are always honoured. Unknown/inactive users fail
        closed (``user_has_permission`` returns False for them).
        """
        if user_id is None:
            return {'success': False, 'message': 'ব্যবহারকারী প্রয়োজন'}
        if self._permission_manager is not None:
            allowed = self._permission_manager.user_has_permission(
                user_id, permission)
        else:
            from auth.permissions import PermissionManager
            allowed = PermissionManager(
                db=self.db).user_has_permission(user_id, permission)
        if not allowed:
            return {'success': False,
                    'message': 'এই কাজের অনুমতি নেই'}
        return None

    # -- input parsing -----------------------------------------------------
    @staticmethod
    def _money(value, field):
        try:
            amount = quantize_bdt(value)
        except (ValueError, TypeError, ArithmeticError):
            raise _SaleError(f'অবৈধ পরিমাণ: {field}')
        if amount < 0:
            raise _SaleError(f'{field} ঋণাত্মক হতে পারবে না')
        return amount

    @staticmethod
    def _parse_items(items):
        """Normalise cart items to [(product_id, quantity, line_discount)].

        Only product_id, quantity and an optional per-line discount are
        read from the caller. unit_price/total_price are deliberately
        NOT read here — prices always come from the products table.
        Duplicate lines for one product are merged.
        """
        if not items:
            raise _SaleError('বিক্রয়ে কমপক্ষে একটি পণ্য প্রয়োজন')
        merged = {}
        for item in items:
            if not isinstance(item, dict):
                raise _SaleError('পণ্যের তথ্য সঠিক নয়')
            product_id = item.get('product_id')
            quantity = item.get('quantity')
            # Quantities and ids must be whole numbers; a float like 1.5
            # must be rejected, never silently truncated to 1.
            if isinstance(product_id, bool) or isinstance(quantity, bool):
                raise _SaleError('পণ্যের তথ্য সঠিক নয়')
            if isinstance(product_id, str) and product_id.strip().isdigit():
                product_id = int(product_id)
            if isinstance(quantity, str) and quantity.strip().isdigit():
                quantity = int(quantity)
            if not isinstance(product_id, int) \
                    or not isinstance(quantity, int):
                raise _SaleError('পণ্যের তথ্য সঠিক নয়')
            if quantity <= 0:
                raise _SaleError('পরিমাণ ১ বা তার বেশি হতে হবে')
            line_discount = SaleManager._money(
                item.get('discount', 0), 'ছাড়')
            if product_id in merged:
                old_qty, old_disc = merged[product_id]
                merged[product_id] = (old_qty + quantity,
                                      old_disc + line_discount)
            else:
                merged[product_id] = (quantity, line_discount)
        return [(pid, qty, disc) for pid, (qty, disc) in merged.items()]

    # -- sale creation -----------------------------------------------------
    def create_sale(self, customer_id, user_id, items, discount=0, tax=0,
                    paid_amount=0, payment_method="cash", notes=""):
        denied = self._require_permission(user_id, 'create_sale')
        if denied:
            return denied
        try:
            lines = self._parse_items(items)
            discount = self._money(discount, 'ছাড়')
            tax = self._money(tax, 'ট্যাক্স')
            paid_amount = self._money(paid_amount, 'প্রদত্ত পরিমাণ')
        except _SaleError as exc:
            return {'success': False, 'message': str(exc)}
        if payment_method not in PAYMENT_METHODS:
            return {'success': False,
                    'message': 'অবৈধ পেমেন্ট মাধ্যম'}

        last_error = None
        for _attempt in range(MAX_INVOICE_ATTEMPTS):
            try:
                with self.db.get_cursor() as cursor:
                    result = self._insert_sale(
                        cursor, customer_id, user_id, lines, discount,
                        tax, paid_amount, payment_method, notes or "")
                break  # committed; get_cursor commits on clean exit
            except sqlite3.IntegrityError as exc:
                # Only an invoice collision is retried (fresh number);
                # every other integrity failure (bad FK, ...) is a real
                # rejection. The failed attempt was rolled back, so no
                # partial sale survives.
                if 'invoice_no' in str(exc):
                    last_error = exc
                    logger.warning("Invoice collision, retrying: %s", exc)
                    continue
                logger.error("Failed to create sale: %s", exc)
                return {'success': False, 'message': Messages.ERROR_SAVE}
            except _SaleError as exc:
                return {'success': False, 'message': str(exc)}
            except Exception as exc:
                logger.error("Failed to create sale: %s", exc)
                return {'success': False, 'message': Messages.ERROR_SAVE}
        else:
            logger.error("Could not mint a unique invoice number: %s",
                         last_error)
            return {'success': False, 'message': Messages.ERROR_SAVE}

        # Post-commit, best-effort only: sync must never fail or undo a
        # sale that is already saved. (Step 8 owns the offline queue.)
        self._sync_sale(result)
        return result

    def _insert_sale(self, cursor, customer_id, user_id, lines, discount,
                     tax, paid_amount, payment_method, notes):
        """The whole sale inside one open transaction (``cursor``).

        Raises _SaleError (rolls back) on any business rejection.
        Returns the success dict; the caller commits via get_cursor.
        """
        user = cursor.execute(
            "SELECT id FROM users WHERE id = ? AND is_active = 1",
            (user_id,)).fetchone()
        if not user:
            raise _SaleError('ব্যবহারকারী পাওয়া যায়নি')
        if customer_id is not None:
            customer = cursor.execute(
                "SELECT id FROM customers WHERE id = ?", (customer_id,)
            ).fetchone()
            if not customer:
                raise _SaleError('গ্রাহক পাওয়া যায়নি')

        # Resolve every line against the DB: price and stock come from
        # products, never from the caller's cart.
        resolved = []
        subtotal = to_decimal(0)
        for product_id, quantity, line_discount in lines:
            row = cursor.execute(
                "SELECT id, name, sale_price, stock_quantity, is_active"
                " FROM products WHERE id = ?", (product_id,)).fetchone()
            if not row or not row['is_active']:
                raise _SaleError(f'পণ্য পাওয়া যায়নি (ID {product_id})')
            unit_price = quantize_bdt(row['sale_price'])
            line_total = quantize_bdt(unit_price * quantity)
            if line_discount > line_total:
                raise _SaleError(
                    f"ছাড় পণ্যের দামের বেশি হতে পারবে না ({row['name']})")
            if (row['stock_quantity'] or 0) < quantity:
                raise _SaleError(
                    f"স্টক অপর্যাপ্ত: {row['name']} — আছে "
                    f"{row['stock_quantity'] or 0}, চাওয়া {quantity}")
            resolved.append({
                'product_id': product_id,
                'product_name': row['name'],
                'quantity': quantity,
                'unit_price': unit_price,
                'line_discount': line_discount,
                'line_total': quantize_bdt(line_total - line_discount),
                # Stock read here, before the guarded UPDATE below; the
                # ledger line written after the UPDATE uses it as
                # stock_before (same-transaction read, same as the
                # product/stock.py pattern).
                'stock_before': int(row['stock_quantity'] or 0),
            })
            subtotal += quantize_bdt(line_total - line_discount)
        subtotal = quantize_bdt(subtotal)
        if discount > subtotal:
            raise _SaleError('ছাড় মোট দামের বেশি হতে পারবে না')
        total_amount = quantize_bdt(subtotal - discount + tax)
        if paid_amount > total_amount:
            raise _SaleError('প্রদত্ত পরিমাণ মোট দামের বেশি হতে পারবে না')
        due_amount = quantize_bdt(total_amount - paid_amount)

        invoice_no = generate_invoice_no()
        created_at = get_current_datetime()
        cursor.execute(
            """INSERT INTO sales (invoice_no, customer_id, user_id,
                   total_amount, discount, tax, paid_amount, due_amount,
                   payment_method, notes, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (invoice_no, customer_id, user_id, to_db_money(total_amount),
             to_db_money(discount), to_db_money(tax),
             to_db_money(paid_amount), to_db_money(due_amount),
             payment_method, notes, created_at))
        sale_id = cursor.lastrowid

        for line in resolved:
            cursor.execute(
                """INSERT INTO sale_items (sale_id, product_id, quantity,
                       unit_price, total_price, discount)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (sale_id, line['product_id'], line['quantity'],
                 to_db_money(line['unit_price']),
                 to_db_money(line['line_total'] + line['line_discount']),
                 to_db_money(line['line_discount'])))
            # Atomic stock guard: the update only matches when enough
            # stock is still there, so a concurrent sale cannot push
            # stock below zero even if both passed the check above.
            cursor.execute(
                "UPDATE products SET stock_quantity = stock_quantity - ?"
                " WHERE id = ? AND stock_quantity >= ?",
                (line['quantity'], line['product_id'], line['quantity']))
            if cursor.rowcount != 1:
                raise _SaleError(
                    f"স্টক অপর্যাপ্ত: {line['product_name']}")
            # Step 8 gap fix: every committed sale line also writes one
            # stock_movements ledger row (negative qty, type 'sale') in
            # the SAME transaction, so the ledger always matches the
            # stock change. reference carries the invoice (the ledger
            # table has no sale_id column).
            cursor.execute(
                """INSERT INTO stock_movements
                       (product_id, movement_type, quantity, stock_before,
                        stock_after, reason, reference, user_id)
                   VALUES (?, 'sale', ?, ?, ?, ?, ?, ?)""",
                (line['product_id'], -line['quantity'],
                 line['stock_before'],
                 line['stock_before'] - line['quantity'],
                 'বিক্রয়', invoice_no, user_id))

        # Customer totals + loyalty, in the same transaction.
        points_earned = 0
        if customer_id is not None:
            cursor.execute(
                "UPDATE customers SET total_purchase = total_purchase + ?"
                " WHERE id = ?", (to_db_money(total_amount), customer_id))
            points_earned = int(total_amount // LOYALTY_POINTS_PER_BDT)
            if points_earned > 0:
                cursor.execute(
                    "UPDATE customers SET loyalty_points ="
                    " COALESCE(loyalty_points, 0) + ? WHERE id = ?",
                    (points_earned, customer_id))
                cursor.execute(
                    """INSERT INTO loyalty_transactions
                           (customer_id, points, transaction_type,
                            description) VALUES (?, ?, 'earn', ?)""",
                    (customer_id, points_earned,
                     f"Sale {invoice_no}"))

        # Payment record for what was actually paid now.
        if paid_amount > 0:
            cursor.execute(
                """INSERT INTO payment_transactions
                       (sale_id, payment_method, amount, transaction_id,
                        status) VALUES (?, ?, ?, ?, 'success')""",
                (sale_id, payment_method, to_db_money(paid_amount),
                 invoice_no))

        record_audit(
            cursor.connection, user_id, 'sale_create', 'sale', sale_id,
            {'invoice_no': invoice_no,
             'total_amount': str(total_amount),
             'discount': str(discount), 'tax': str(tax),
             'paid_amount': str(paid_amount),
             'due_amount': str(due_amount),
             'payment_method': payment_method,
             'customer_id': customer_id,
             'items': len(resolved),
             'points_earned': points_earned})

        return {'success': True, 'message': Messages.SUCCESS_SALE,
                'invoice_no': invoice_no, 'sale_id': sale_id,
                'total_amount': to_db_money(total_amount),
                'discount': to_db_money(discount),
                'tax': to_db_money(tax),
                'paid_amount': to_db_money(paid_amount),
                'due_amount': to_db_money(due_amount),
                'points_earned': points_earned,
                '_lines': resolved,
                '_customer_id': customer_id,
                '_payment_method': payment_method}

    def _sync_sale(self, result):
        """Best-effort post-commit sync; never raises into the caller."""
        sync = self.sync
        if sync is None:
            return
        sale_id = result['sale_id']
        invoice_no = result['invoice_no']
        items = result.pop('_lines')
        customer_id = result.pop('_customer_id')
        payment_method = result.pop('_payment_method')
        total_amount = result['total_amount']
        paid_amount = result['paid_amount']
        sync_id = f"SALE_{sale_id}"
        calls = [
            (sync.sync_sale_inventory, (items, sync_id)),
            (sync.sync_sale_report, ({
                'total': total_amount,
                'discount': result.get('discount', 0),
                'payment_method': payment_method}, sync_id)),
            (sync.sync_payment_transaction, ({
                'sale_id': sale_id, 'method': payment_method,
                'amount': paid_amount, 'transaction_id': invoice_no,
                'status': 'success'}, sync_id)),
            (sync.sync_to_cloud, ('SALE', {
                'sale_id': sale_id, 'invoice_no': invoice_no,
                'total': total_amount}, sync_id)),
            (sync.sync_backup_trigger, ('SALES_DATA', sync_id)),
        ]
        if customer_id:
            calls.append((sync.sync_sale_loyalty,
                          (customer_id, total_amount, sync_id)))
            calls.append((sync.sync_customer_purchase_history,
                          (customer_id, sale_id, sync_id)))
        for item in items:
            calls.append((sync.sync_low_stock_alert,
                          (item['product_id'], sync_id)))
        for func, args in calls:
            try:
                func(*args)
            except Exception as exc:  # sync must never break a saved sale
                logger.warning("Sale sync step %s failed (sale %s kept): %s",
                               getattr(func, '__name__', func), sale_id, exc)

    # -- returns / refunds -------------------------------------------------
    def return_sale(self, sale_id, user_id, items=None, reason=""):
        """Return a sale (full when ``items`` is None, else partial).

        ``items`` is a list of {'product_id': int, 'quantity': int}.
        Stock is restored, totals/paid/due are reduced, loyalty points
        earned on the returned value are reversed, a refund payment row
        records cash actually handed back, and an audit row is written —
        all in one transaction. Returning more than was sold (or returning
        the same line twice) is rejected.
        """
        denied = self._require_permission(user_id, 'manage_refund')
        if denied:
            return denied
        try:
            with self.db.get_cursor() as cursor:
                return self._return_in_transaction(
                    cursor, sale_id, user_id, items, reason or "")
        except _SaleError as exc:
            return {'success': False, 'message': str(exc)}
        except Exception as exc:
            logger.error("Failed to return sale %s: %s", sale_id, exc)
            return {'success': False, 'message': Messages.ERROR_SAVE}

    def _return_in_transaction(self, cursor, sale_id, user_id, items,
                               reason):
        sale = cursor.execute(
            "SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        if not sale:
            raise _SaleError('বিক্রয় পাওয়া যায়নি')
        if sale['status'] == 'returned':
            raise _SaleError('এই বিক্রয় ইতিমধ্যে সম্পূর্ণ ফেরত হয়েছে')

        sold = cursor.execute(
            "SELECT * FROM sale_items WHERE sale_id = ? ORDER BY id",
            (sale_id,)).fetchall()
        if not sold:
            raise _SaleError('এই বিক্রয়ে কোনো পণ্য নেই')
        by_product = {row['product_id']: row for row in sold}

        if items is None:
            wanted = {row['product_id']:
                      row['quantity'] - (row['returned_quantity'] or 0)
                      for row in sold}
        else:
            wanted = {}
            for item in items:
                try:
                    pid = int(item['product_id'])
                    qty = int(item['quantity'])
                except (KeyError, TypeError, ValueError):
                    raise _SaleError('ফেরতের তথ্য সঠিক নয়')
                if qty <= 0:
                    raise _SaleError('ফেরতের পরিমাণ ১ বা তার বেশি হতে হবে')
                if pid not in by_product:
                    raise _SaleError(
                        f'এই পণ্য বিক্রয়ে ছিল না (ID {pid})')
                wanted[pid] = wanted.get(pid, 0) + qty

        refund_total = to_decimal(0)
        return_lines = []
        for pid, qty in wanted.items():
            if qty <= 0:
                continue
            row = by_product[pid]
            remaining = row['quantity'] - (row['returned_quantity'] or 0)
            if qty > remaining:
                raise _SaleError(
                    f"ফেরতের পরিমাণ বিক্রয়ের বেশি: পণ্য ID {pid} — "
                    f"ফেরতযোগ্য {remaining}, চাওয়া {qty}")
            net_line = (quantize_bdt(row['total_price'])
                        - quantize_bdt(row['discount'] or 0))
            # Pro-rata share of the line's net value.
            refund_line = quantize_bdt(
                net_line * qty / row['quantity'])
            refund_total += refund_line
            return_lines.append((pid, qty, refund_line))
        if not return_lines:
            raise _SaleError('ফেরতের কিছু নেই — সব ইতিমধ্যে ফেরত হয়েছে')
        refund_total = quantize_bdt(refund_total)

        total = quantize_bdt(sale['total_amount'])
        paid = quantize_bdt(sale['paid_amount'])
        # Cash actually handed back: never more than was paid; the rest
        # of the refund shrinks what the customer still owes (due).
        refund_paid = min(paid, refund_total)
        new_total = quantize_bdt(total - refund_total)
        new_paid = quantize_bdt(paid - refund_paid)
        new_due = max(to_decimal(0), quantize_bdt(new_total - new_paid))

        for pid, qty, _refund_line in return_lines:
            stock_row = cursor.execute(
                "SELECT stock_quantity FROM products WHERE id = ?",
                (pid,)).fetchone()
            stock_before = int(
                (stock_row['stock_quantity'] or 0) if stock_row else 0)
            cursor.execute(
                "UPDATE products SET stock_quantity = stock_quantity + ?"
                " WHERE id = ?", (qty, pid))
            # Step 8 gap fix: a return writes a positive ledger line
            # (type 'return') in the same transaction as the stock
            # restore, mirroring the sale line above.
            cursor.execute(
                """INSERT INTO stock_movements
                       (product_id, movement_type, quantity, stock_before,
                        stock_after, reason, reference, user_id)
                   VALUES (?, 'return', ?, ?, ?, ?, ?, ?)""",
                (pid, qty, stock_before, stock_before + qty,
                 'ফেরত', sale['invoice_no'], user_id))
            cursor.execute(
                "UPDATE sale_items SET returned_quantity ="
                " COALESCE(returned_quantity, 0) + ?"
                " WHERE sale_id = ? AND product_id = ?",
                (qty, sale_id, pid))

        fully_returned = all(
            (row['returned_quantity'] or 0)
            + wanted.get(row['product_id'], 0) == row['quantity']
            for row in sold)
        new_status = 'returned' if fully_returned else 'partially_returned'
        cursor.execute(
            "UPDATE sales SET total_amount = ?, paid_amount = ?,"
            " due_amount = ?, status = ? WHERE id = ?",
            (to_db_money(new_total), to_db_money(new_paid),
             to_db_money(new_due), new_status, sale_id))

        customer_id = sale['customer_id']
        points_reversed = 0
        if customer_id is not None:
            cursor.execute(
                "UPDATE customers SET total_purchase = total_purchase - ?"
                " WHERE id = ?", (to_db_money(refund_total), customer_id))
            points_reversed = int(refund_total // LOYALTY_POINTS_PER_BDT)
            if points_reversed > 0:
                row = cursor.execute(
                    "SELECT COALESCE(loyalty_points, 0) AS pts"
                    " FROM customers WHERE id = ?", (customer_id,)
                ).fetchone()
                points_reversed = min(points_reversed,
                                      row['pts'] if row else 0)
                if points_reversed > 0:
                    cursor.execute(
                        "UPDATE customers SET loyalty_points ="
                        " COALESCE(loyalty_points, 0) - ? WHERE id = ?",
                        (points_reversed, customer_id))
                    cursor.execute(
                        """INSERT INTO loyalty_transactions
                               (customer_id, points, transaction_type,
                                description) VALUES (?, ?, 'return', ?)""",
                        (customer_id, -points_reversed,
                         f"Return {sale['invoice_no']}"))

        if refund_paid > 0:
            cursor.execute(
                """INSERT INTO payment_transactions
                       (sale_id, payment_method, amount, transaction_id,
                        status) VALUES (?, ?, ?, ?, 'refunded')""",
                (sale_id, sale['payment_method'],
                 to_db_money(-refund_paid), sale['invoice_no']))

        record_audit(
            cursor.connection, user_id, 'sale_return', 'sale', sale_id,
            {'invoice_no': sale['invoice_no'],
             'refund_total': str(refund_total),
             'refund_paid': str(refund_paid),
             'reason': reason,
             'lines': [{'product_id': pid, 'quantity': qty}
                       for pid, qty, _ in return_lines],
             'new_status': new_status,
             'points_reversed': points_reversed})

        return {'success': True, 'message': 'ফেরত সফল হয়েছে',
                'invoice_no': sale['invoice_no'], 'sale_id': sale_id,
                'refund_total': to_db_money(refund_total),
                'refund_paid': to_db_money(refund_paid),
                'total_amount': to_db_money(new_total),
                'paid_amount': to_db_money(new_paid),
                'due_amount': to_db_money(new_due),
                'status': new_status,
                'points_reversed': points_reversed}

    # -- due payments ------------------------------------------------------
    def record_payment(self, sale_id, user_id, amount, payment_method="cash",
                       transaction_id=None):
        """Record a payment against a sale's due (বাকি).

        ``amount`` must be positive and no more than the sale's current
        due. Paid/due move together in one transaction with the payment
        row and the audit row.
        """
        denied = self._require_permission(user_id, 'create_sale')
        if denied:
            return denied
        try:
            amount = self._money(amount, 'পেমেন্টের পরিমাণ')
        except _SaleError as exc:
            return {'success': False, 'message': str(exc)}
        if amount <= 0:
            return {'success': False,
                    'message': 'পেমেন্টের পরিমাণ ০-এর বেশি হতে হবে'}
        if payment_method not in PAYMENT_METHODS:
            return {'success': False, 'message': 'অবৈধ পেমেন্ট মাধ্যম'}
        try:
            with self.db.get_cursor() as cursor:
                sale = cursor.execute(
                    "SELECT * FROM sales WHERE id = ?", (sale_id,)
                ).fetchone()
                if not sale:
                    raise _SaleError('বিক্রয় পাওয়া যায়নি')
                if sale['status'] == 'returned':
                    raise _SaleError('ফেরত হওয়া বিক্রয়ে পেমেন্ট নেওয়া যায় না')
                due = quantize_bdt(sale['due_amount'])
                if amount > due:
                    raise _SaleError(
                        f'পেমেন্ট বাকির বেশি হতে পারবে না (বাকি ৳{due})')
                cursor.execute(
                    "UPDATE sales SET paid_amount = paid_amount + ?,"
                    " due_amount = due_amount - ?"
                    " WHERE id = ? AND due_amount >= ?",
                    (to_db_money(amount), to_db_money(amount), sale_id,
                     to_db_money(amount)))
                if cursor.rowcount != 1:
                    raise _SaleError('পেমেন্ট সংরক্ষণ করা যায়নি')
                cursor.execute(
                    """INSERT INTO payment_transactions
                           (sale_id, payment_method, amount,
                            transaction_id, status)
                       VALUES (?, ?, ?, ?, 'success')""",
                    (sale_id, payment_method, to_db_money(amount),
                     transaction_id or sale['invoice_no']))
                record_audit(
                    cursor.connection, user_id, 'sale_payment', 'sale',
                    sale_id,
                    {'invoice_no': sale['invoice_no'],
                     'amount': str(amount),
                     'payment_method': payment_method,
                     'due_before': str(due),
                     'due_after': str(quantize_bdt(due - amount))})
                return {'success': True,
                        'message': Messages.SUCCESS_PAYMENT,
                        'sale_id': sale_id,
                        'invoice_no': sale['invoice_no'],
                        'paid_amount': to_db_money(
                            quantize_bdt(sale['paid_amount']) + amount),
                        'due_amount': to_db_money(
                            quantize_bdt(due - amount))}
        except _SaleError as exc:
            return {'success': False, 'message': str(exc)}
        except Exception as exc:
            logger.error("Failed to record payment for sale %s: %s",
                         sale_id, exc)
            return {'success': False, 'message': Messages.ERROR_SAVE}

    def get_sale_payments(self, sale_id):
        """All payment/refund rows for one sale, oldest first."""
        return self.db.fetch_all(
            "SELECT * FROM payment_transactions WHERE sale_id = ?"
            " ORDER BY created_at, id", (sale_id,))

    def get_customer_due(self, customer_id):
        """Total outstanding due (বাকি) for one customer, in BDT."""
        row = self.db.fetch_one(
            "SELECT COALESCE(SUM(due_amount), 0) AS due FROM sales"
            " WHERE customer_id = ? AND due_amount > 0",
            (customer_id,))
        return to_db_money(row['due']) if row else 0.0

    def get_customer_dues(self, customer_id):
        """Open-due sales for one customer, oldest first."""
        return self.db.fetch_all(
            "SELECT * FROM sales WHERE customer_id = ?"
            " AND due_amount > 0 ORDER BY created_at, id", (customer_id,))

    # -- reads (unchanged behaviour) ---------------------------------------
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
