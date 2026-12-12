"""SmartShop POS - Customer Management

Step 5: a customer's group is actually stored (``customer_group_id``,
resolved from the group name — the group is created when it does not
exist yet). Customer due is always DERIVED from the sales ledger
(``SUM(total_amount - paid_amount)`` over non-cancelled sales) — the
stored ``customers.total_purchase`` column is never trusted for due.
Mutations are permission-gated per the Step 4 matrix when a ``user_id``
actor is given; ``user_id=None`` keeps the legacy unattributed path.
"""
import sqlite3

from core.money import quantize_bdt, to_db_money
from db import get_db
from utils import validate_email

_MSG_NO_PERMISSION = "এই কাজের অনুমতি নেই"

# Sales statuses that must never count towards a customer's due.
_CANCELLED_SALE_STATUSES = ("cancelled", "void")


class CustomerManager:
    def __init__(self, db=None, permission_manager=None):
        # ``db`` is injectable for tests and then stays pinned. When it
        # is not injected, resolve ``get_db()`` on each access instead
        # of caching it here: the module singleton outlives any one
        # DatabaseManager (tests swap in per-test temp DBs and delete
        # them; restore closes the live one), and a cached instance
        # whose directory is gone fails every later query with
        # 'unable to open database file' — the same stale-binding bug
        # as ProductManager, in the same sales window.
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
            return {"success": False, "message": _MSG_NO_PERMISSION}
        return None

    def _resolve_group_id(self, group_name):
        """Group name -> id (creating the group when missing), or None."""
        from customer.customer_group import CustomerGroupManager
        return CustomerGroupManager(db=self.db).resolve_group_id(group_name)
    
    def get_all_customers(self):
        query = "SELECT * FROM customers WHERE is_active = 1 ORDER BY name"
        return self.db.fetch_all(query)
    
    def add_customer(self, name, phone, email='', address='',
                     customer_group='Regular', user_id=None):
        denied = self._require_permission(user_id, 'create_customer')
        if denied:
            return denied
        # Input validation
        if not name or not isinstance(name, str) or len(name.strip()) < 2:
            return {'success': False, 'message': 'নাম অবশ্যই ২ অক্ষরের বেশি হতে হবে'}

        if not phone or not isinstance(phone, str):
            return {'success': False, 'message': 'ফোন নম্বর প্রয়োজন'}

        if email:
            email_validation = validate_email(email)
            if email_validation is not True:
                return {'success': False, 'message': email_validation}

        # Check if phone already exists
        existing = self.db.fetch_one("SELECT id FROM customers WHERE phone = ?", (phone,))
        if existing:
            return {'success': False, 'message': 'ফোন নম্বর ইতিমধ্যে আছে'}

        # The group is stored, not dropped: resolve the name to its id
        # (creating the group when it does not exist yet).
        group_id = self._resolve_group_id(customer_group)

        query = """
            INSERT INTO customers (name, phone, email, address, customer_group_id)
            VALUES (?, ?, ?, ?, ?)
        """
        try:
            customer_id = self.db.execute(
                query, (name, phone, email, address, group_id))
        except sqlite3.IntegrityError:
            return {'success': False, 'message': 'ফোন নম্বর ইতিমধ্যে আছে'}
        return {'success': True, 'customer_id': customer_id}

    def create_customer(self, **kwargs):
        """Alias for add_customer for compatibility"""
        return self.add_customer(
            kwargs.get('name'),
            kwargs.get('phone'),
            kwargs.get('email', ''),
            kwargs.get('address', ''),
            kwargs.get('customer_group', 'Regular'),
            user_id=kwargs.get('user_id'),
        )
    
    def get_customer_by_id(self, customer_id):
        query = "SELECT * FROM customers WHERE id = ?"
        return self.db.fetch_one(query, (customer_id,))

    def get_customer_by_phone(self, phone):
        """Get customer by phone number"""
        query = "SELECT * FROM customers WHERE phone = ? AND is_active = 1"
        return self.db.fetch_one(query, (phone,))

    def search_customers(self, search_term):
        """Search customers by name or phone"""
        query = """
            SELECT * FROM customers
            WHERE (name LIKE ? OR phone LIKE ?) AND is_active = 1
            ORDER BY name
        """
        search = f"%{search_term}%"
        return self.db.fetch_all(query, (search, search))

    def update_customer(self, customer_id, **kwargs):
        """Update customer information (SQL Injection Safe)"""
        user_id = kwargs.pop('user_id', None)
        denied = self._require_permission(user_id, 'update_customer')
        if denied:
            return denied
        # Input validation for email if provided
        if 'email' in kwargs and kwargs['email']:
            email_validation = validate_email(kwargs['email'])
            if email_validation is not True:
                return {'success': False, 'message': email_validation}

        # Input validation for name if provided
        if 'name' in kwargs and kwargs['name']:
            if len(kwargs['name'].strip()) < 2:
                return {'success': False, 'message': 'নাম অবশ্যই ২ অক্ষরের বেশি হতে হবে'}

        # Allowed fields to prevent SQL injection. Only real customers
        # columns are listed: the old list contained 'credit_limit' and
        # 'notes', which do not exist in the table and broke every update
        # that passed them. 'customer_group' (a name) is translated to
        # 'customer_group_id' below.
        allowed_fields = {'name', 'phone', 'email', 'address',
                          'customer_group', 'customer_group_id'}
        fields = []
        values = []

        for key, value in kwargs.items():
            # Only allow whitelisted fields
            if key not in allowed_fields or value is None:
                continue
            if key == 'customer_group':
                fields.append("customer_group_id = ?")
                values.append(self._resolve_group_id(value))
            else:
                fields.append(f"{key} = ?")
                values.append(value)

        if not fields:
            return {'success': False, 'message': 'No fields to update'}

        # Build parameterized query safely
        values.append(customer_id)
        query = f"UPDATE customers SET {', '.join(fields)} WHERE id = ?"
        try:
            self.db.execute(query, tuple(values))
        except sqlite3.IntegrityError:
            return {'success': False, 'message': 'ফোন নম্বর ইতিমধ্যে আছে'}
        return {'success': True}

    def delete_customer(self, customer_id, user_id=None):
        """Soft delete customer (set is_active = 0)"""
        denied = self._require_permission(user_id, 'delete_customer')
        if denied:
            return denied
        self.db.execute("UPDATE customers SET is_active = 0 WHERE id = ?", (customer_id,))
        return {'success': True}

    # -- derived due + ledger ----------------------------------------------
    def get_customer_due(self, customer_id):
        """Customer's outstanding due, DERIVED from the sales ledger.

        ``SUM(total_amount - paid_amount)`` over the customer's
        non-cancelled sales. The stored ``customers.total_purchase``
        column is never used here: it is a cached lifetime total, not a
        due, and trusting it would hide payments and returns. Returns a
        float (BDT, 2dp); 0.0 when the customer has no open sales.
        """
        placeholders = ", ".join("?" for _ in _CANCELLED_SALE_STATUSES)
        row = self.db.fetch_one(
            f"SELECT COALESCE(SUM(total_amount - paid_amount), 0) AS due"
            f" FROM sales WHERE customer_id = ?"
            f" AND status NOT IN ({placeholders})",
            (customer_id,) + _CANCELLED_SALE_STATUSES)
        due = quantize_bdt(row["due"] if row else 0)
        if due < 0:
            due = quantize_bdt(0)
        return float(due)

    def get_customer_ledger(self, customer_id):
        """Per-sale due lines for a customer (the ledger behind the due).

        One row per non-cancelled sale: invoice, totals, paid, the
        derived due for that sale, status and date — newest first.
        """
        placeholders = ", ".join("?" for _ in _CANCELLED_SALE_STATUSES)
        rows = self.db.fetch_all(
            f"SELECT id, invoice_no, total_amount, paid_amount,"
            f" (total_amount - paid_amount) AS due, status, created_at"
            f" FROM sales WHERE customer_id = ?"
            f" AND status NOT IN ({placeholders})"
            f" ORDER BY created_at DESC, id DESC",
            (customer_id,) + _CANCELLED_SALE_STATUSES)
        for row in rows:
            row["due"] = to_db_money(max(quantize_bdt(row["due"] or 0), 0))
        return rows

    def get_customer_with_due(self, customer_id):
        """Customer row plus its derived ``due_amount`` and group name."""
        row = self.get_customer_by_id(customer_id)
        if not row:
            return None
        row["due_amount"] = self.get_customer_due(customer_id)
        group = None
        if row.get("customer_group_id"):
            group = self.db.fetch_one(
                "SELECT name FROM customer_groups WHERE id = ?",
                (row["customer_group_id"],))
        row["customer_group"] = group["name"] if group else None
        return row

_customer_manager = None

def get_customer_manager(db=None):
    global _customer_manager
    if _customer_manager is None:
        _customer_manager = CustomerManager(db=db)
    return _customer_manager
