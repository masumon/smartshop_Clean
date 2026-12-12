"""SmartShop POS - Loyalty Program (Step 5)

Balance (customers.loyalty_points) and ledger (loyalty_transactions)
are always written in a single transaction via db.get_cursor(), which
commits on success and rolls back on any error -- so a failed ledger
insert can never leave points applied without a ledger row (or the
reverse). A redeem can never take the balance negative: the UPDATE is
conditional on the balance covering the redemption, so an insufficient
balance matches no row and nothing changes.

Earn rule (see loyalty_module.points_engine): 1 point per ৳100 of sale
total (floor). :meth:`LoyaltyManager.earn_on_sale` applies it after a
sale; quotation conversion earns through the same rule inside its own
sale transaction, so points and the sale commit or roll back together.

Permission gates: ``manage_loyalty_earn`` for earning, ``manage_loyalty_redeem`` for
redeeming (Cashier/Manager/Admin). When ``user_id`` is None the gate is
skipped -- the legacy desktop path, which runs as the signed-in user
without passing an id yet (Step 11 UI passes the session user).
"""
from db import get_db

from core.audit import record_audit
from loyalty_module.points_engine import earn_points_for_amount


def _valid_points(points):
    return isinstance(points, int) and not isinstance(points, bool) \
        and points > 0


class LoyaltyManager:
    def __init__(self, db=None):
        # Optional db injection (tests / DI); default is the global DB.
        self.db = db if db is not None else get_db()

    # -- permissions -------------------------------------------------------
    def _allowed(self, user_id, permission):
        """True when no user is given (legacy path) or the user holds it."""
        if user_id is None:
            return True
        try:
            from auth.permissions import PermissionManager
            return PermissionManager(db=self.db).user_has_permission(
                user_id, permission)
        except Exception:
            return False

    @staticmethod
    def _audit(cursor, user_id, action, customer_id, details):
        # Joins the caller's transaction (same connection, already open).
        record_audit(cursor.connection, user_id, action, "customer",
                     customer_id, details)

    def get_customer_points(self, customer_id):
        query = "SELECT loyalty_points FROM customers WHERE id = ?"
        result = self.db.fetch_one(query, (customer_id,))
        return (result['loyalty_points'] or 0) if result else 0

    def get_ledger(self, customer_id, limit=100):
        """Ledger rows for a customer, newest last (audit order)."""
        return self.db.fetch_all(
            "SELECT * FROM loyalty_transactions WHERE customer_id = ?"
            " ORDER BY id LIMIT ?",
            (customer_id, limit),
        )

    def add_points(self, customer_id, points, description='', user_id=None):
        if not _valid_points(points):
            return {'success': False, 'message': 'সঠিক পয়েন্টের সংখ্যা দিন'}
        if not self._allowed(user_id, 'manage_loyalty_earn'):
            return {'success': False, 'message': 'এই কাজের অনুমতি নেই'}
        with self.db.get_cursor() as cursor:
            cursor.execute(
                "UPDATE customers"
                " SET loyalty_points = COALESCE(loyalty_points, 0) + ?"
                " WHERE id = ?",
                (points, customer_id),
            )
            if cursor.rowcount != 1:
                return {'success': False, 'message': 'গ্রাহক পাওয়া যায়নি'}
            cursor.execute("""
                INSERT INTO loyalty_transactions (customer_id, points, transaction_type, description)
                VALUES (?, ?, 'earn', ?)
            """, (customer_id, points, description))
            row = cursor.execute(
                "SELECT loyalty_points FROM customers WHERE id = ?",
                (customer_id,),
            ).fetchone()
            new_points = row[0] or 0
            self._audit(cursor, user_id, 'loyalty.earn', customer_id,
                        {'points': points, 'balance': new_points,
                         'description': description})
        return {'success': True, 'points': new_points}

    def earn_on_sale(self, customer_id, sale_total, user_id=None,
                     sale_id=None, description=None):
        """Earn points for a sale: 1 point per ৳100 of sale total.

        Returns ``{'success', 'points' (new balance), 'earned'}``.
        A total under ৳100 earns 0 points and writes no ledger row.
        """
        if not customer_id:
            return {'success': False, 'message': 'গ্রাহক প্রয়োজন'}
        if not self._allowed(user_id, 'manage_loyalty_earn'):
            return {'success': False, 'message': 'এই কাজের অনুমতি নেই'}
        try:
            earned = earn_points_for_amount(sale_total)
        except (ValueError, TypeError):
            return {'success': False, 'message': 'সঠিক বিক্রয় মোট দিন'}
        if earned <= 0:
            return {'success': True, 'points': self.get_customer_points(customer_id),
                    'earned': 0}
        result = self.add_points(
            customer_id, earned,
            description or (f"Sale {sale_id}" if sale_id else "Sale"),
            user_id=user_id)
        if not result['success']:
            return result
        return {'success': True, 'points': result['points'], 'earned': earned}

    def redeem_points(self, customer_id, points,
                      description='Points redeemed', user_id=None):
        if not _valid_points(points):
            return {'success': False, 'message': 'সঠিক পয়েন্টের সংখ্যা দিন'}
        if not self._allowed(user_id, 'manage_loyalty_redeem'):
            return {'success': False, 'message': 'এই কাজের অনুমতি নেই'}
        with self.db.get_cursor() as cursor:
            # Conditional update: insufficient balance (or unknown
            # customer) matches no row, so nothing changes.
            cursor.execute(
                "UPDATE customers"
                " SET loyalty_points = COALESCE(loyalty_points, 0) - ?"
                " WHERE id = ? AND COALESCE(loyalty_points, 0) >= ?",
                (points, customer_id, points),
            )
            if cursor.rowcount != 1:
                exists = cursor.execute(
                    "SELECT 1 FROM customers WHERE id = ?", (customer_id,)
                ).fetchone()
                if not exists:
                    return {'success': False, 'message': 'গ্রাহক পাওয়া যায়নি'}
                return {'success': False, 'message': 'পর্যাপ্ত পয়েন্ট নেই'}
            cursor.execute("""
                INSERT INTO loyalty_transactions (customer_id, points, transaction_type, description)
                VALUES (?, ?, 'redeem', ?)
            """, (customer_id, points, description))
            row = cursor.execute(
                "SELECT loyalty_points FROM customers WHERE id = ?",
                (customer_id,),
            ).fetchone()
            new_points = row[0] or 0
            self._audit(cursor, user_id, 'loyalty.redeem', customer_id,
                        {'points': points, 'balance': new_points,
                         'description': description})
        return {'success': True, 'points': new_points}

_loyalty_manager = None

def get_loyalty_manager():
    global _loyalty_manager
    if _loyalty_manager is None:
        _loyalty_manager = LoyaltyManager()
    return _loyalty_manager
