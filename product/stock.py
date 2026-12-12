"""SmartShop POS - Stock Management (Step 5)

Stock changes are REAL and atomic: every movement writes one row in the
``stock_movements`` ledger AND updates ``products.stock_quantity`` AND
writes an audit row, all in a single transaction. Any failure (unknown
product, invalid type, would-be negative stock) rolls everything back —
nothing is ever half-saved.

* ``movement_type`` is one of purchase / sale / adjustment / return.
* ``quantity`` is signed: positive = stock in, negative = stock out.
* Stock can never go negative: the code pre-checks the resulting level,
  the UPDATE is guarded (``stock_quantity + ? >= 0``), and the
  ``trg_products_stock_non_negative`` DB trigger (db.py migration v8) is
  the final backstop for any other writer.
* Low stock is per-product: a product is low when its stock is at or
  below its own ``low_stock_alert`` level, never a single fixed number.

Mutations are permission-gated per the Step 4 matrix (``manage_stock``)
when a ``user_id`` actor is given; ``user_id=None`` keeps the legacy
unattributed path (used by older callers / UI code that does not pass an
actor yet).
"""
import logging
import sqlite3

from core.audit import record_audit
from db import get_db

logger = logging.getLogger(__name__)

MOVEMENT_TYPES = ("purchase", "sale", "adjustment", "return")

# Bengali messages returned to the UI / caller.
_MSG_NO_PERMISSION = "এই কাজের অনুমতি নেই"
_MSG_PRODUCT_NOT_FOUND = "পণ্য পাওয়া যায়নি"
_MSG_BAD_TYPE = "অবৈধ স্টক পরিবর্তনের ধরন"
_MSG_ZERO_QTY = "পরিমাণ ০ হতে পারবে না"
_MSG_NEGATIVE = "স্টক ঋণাত্মক হয়ে যাবে — পর্যাপ্ত স্টক নেই"


class _StockError(Exception):
    """A stock movement was rejected; message is safe to show."""


class StockManager:
    def __init__(self, db=None, permission_manager=None):
        # All injectable for tests. Defaults resolve lazily so importing
        # this module never opens the real shop database.
        self._db = db
        self._permission_manager = permission_manager

    @property
    def db(self):
        if self._db is None:
            self._db = get_db()
        return self._db

    # -- permissions -------------------------------------------------------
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
            return {"success": False, "message": _MSG_NO_PERMISSION}
        return None

    # -- core movement -----------------------------------------------------
    def record_movement(self, product_id, movement_type, quantity,
                        reason="", reference=None, unit_cost=None,
                        supplier="", user_id=None):
        """Record one stock movement atomically.

        ``quantity`` is signed (+in / -out) and must not be zero.
        Returns ``{'success': True, 'movement_id', 'stock_before',
        'stock_after'}`` or ``{'success': False, 'message'}``.
        """
        denied = self._require_permission(user_id, "manage_stock")
        if denied:
            return denied
        try:
            if movement_type not in MOVEMENT_TYPES:
                raise _StockError(_MSG_BAD_TYPE)
            if isinstance(quantity, bool) or not isinstance(
                    quantity, (int, float)):
                raise _StockError("পরিমাণ সংখ্যা হতে হবে")
            quantity = int(quantity)
            if quantity == 0:
                raise _StockError(_MSG_ZERO_QTY)
            if unit_cost is not None:
                unit_cost = float(unit_cost)
                if unit_cost < 0:
                    raise _StockError("ক্রয়মূল্য ০ বা তার চেয়ে বেশি হতে হবে")
            with self.db.get_cursor() as cursor:
                row = cursor.execute(
                    "SELECT id, stock_quantity, is_active FROM products"
                    " WHERE id = ?",
                    (product_id,),
                ).fetchone()
                if not row:
                    raise _StockError(_MSG_PRODUCT_NOT_FOUND)
                stock_before = int(row["stock_quantity"] or 0)
                stock_after = stock_before + quantity
                if stock_after < 0:
                    raise _StockError(_MSG_NEGATIVE)
                # Guarded update: even if another writer moved stock
                # between the SELECT and this UPDATE, the row only changes
                # when the result stays non-negative (rowcount 0 = lost race).
                cursor.execute(
                    "UPDATE products SET stock_quantity = stock_quantity + ?"
                    " WHERE id = ? AND stock_quantity + ? >= 0",
                    (quantity, product_id, quantity),
                )
                if cursor.rowcount != 1:
                    raise _StockError(_MSG_NEGATIVE)
                cursor.execute(
                    """INSERT INTO stock_movements
                           (product_id, movement_type, quantity,
                            stock_before, stock_after, unit_cost, supplier,
                            reason, reference, user_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (product_id, movement_type, quantity, stock_before,
                     stock_after, unit_cost, supplier or "",
                     reason or "", reference, user_id),
                )
                movement_id = cursor.lastrowid
                record_audit(
                    cursor.connection, user_id, "stock_movement", "product",
                    product_id,
                    {"movement_type": movement_type, "quantity": quantity,
                     "stock_before": stock_before,
                     "stock_after": stock_after,
                     "reason": reason or "",
                     "reference": reference},
                )
                return {"success": True, "movement_id": movement_id,
                        "stock_before": stock_before,
                        "stock_after": stock_after}
        except _StockError as exc:
            return {"success": False, "message": str(exc)}
        except sqlite3.IntegrityError as exc:
            # Includes the non-negative stock trigger firing on the UPDATE.
            logger.error("Stock movement failed for product %s: %s",
                         product_id, exc)
            return {"success": False, "message": _MSG_NEGATIVE}
        except Exception as exc:
            logger.error("Stock movement failed for product %s: %s",
                         product_id, exc)
            return {"success": False,
                    "message": f"স্টক পরিবর্তন করা যায়নি: {exc}"}

    def add_stock(self, product_id, quantity, cost_price, supplier="",
                  reason="", user_id=None):
        """Legacy purchase entry: stock in from a supplier.

        Kept for the old callers; a purchase movement with the cost and
        supplier recorded. ``quantity`` must be positive.
        """
        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            return {"success": False, "message": "পরিমাণ সংখ্যা হতে হবে"}
        if quantity <= 0:
            return {"success": False,
                    "message": "যোগ করার পরিমাণ ০-এর বেশি হতে হবে"}
        return self.record_movement(
            product_id, "purchase", quantity,
            reason=reason or "ক্রয়",
            reference=supplier or None,
            unit_cost=cost_price, supplier=supplier, user_id=user_id)

    def adjust_stock(self, product_id, quantity_change, reason="",
                     reference=None, user_id=None):
        """Signed stock correction (positive or negative)."""
        return self.record_movement(
            product_id, "adjustment", quantity_change, reason=reason,
            reference=reference, user_id=user_id)

    def remove_stock(self, product_id, quantity, reason="",
                     reference=None, user_id=None):
        """Stock out (sale / damage / return-to-supplier). Positive amount."""
        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            return {"success": False, "message": "পরিমাণ সংখ্যা হতে হবে"}
        if quantity <= 0:
            return {"success": False,
                    "message": "কমানোর পরিমাণ ০-এর বেশি হতে হবে"}
        return self.record_movement(
            product_id, "sale", -quantity, reason=reason,
            reference=reference, user_id=user_id)

    # -- reads ---------------------------------------------------------------
    def get_stock_level(self, product_id):
        """Current stock for a product, or None if it does not exist."""
        row = self.db.fetch_one(
            "SELECT stock_quantity FROM products WHERE id = ?",
            (product_id,))
        return None if row is None else int(row["stock_quantity"] or 0)

    def get_stock_history(self, product_id, limit=50):
        """Newest-first movement ledger for one product."""
        return self.db.fetch_all(
            "SELECT * FROM stock_movements WHERE product_id = ?"
            " ORDER BY created_at DESC, id DESC LIMIT ?",
            (product_id, limit))

    def get_low_stock_products(self):
        """Products at or below their own low_stock_alert level.

        Per-product threshold: a product with alert level 2 is low at
        stock 2, while one with alert level 10 is low at stock 10.
        """
        return self.db.fetch_all(
            "SELECT * FROM products"
            " WHERE stock_quantity <= low_stock_alert AND is_active = 1"
            " ORDER BY stock_quantity ASC, name")

    def get_all_movements(self, limit=100):
        """Newest-first movements across all products (audit view)."""
        return self.db.fetch_all(
            "SELECT * FROM stock_movements"
            " ORDER BY created_at DESC, id DESC LIMIT ?",
            (limit,))


def get_stock_manager(db=None):
    return StockManager(db=db)


# Backwards-compatible module-level instance. The DB connection is lazy
# (resolved on first use), so importing this module is side-effect free.
stock_manager = StockManager()
