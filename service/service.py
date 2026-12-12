"""সার্ভিস ম্যানেজমেন্ট মডিউল (Step 5)

Repair jobs live in the ``services`` table (the old code wrote to a
``service_requests`` table that never existed, so every call failed).
Status follows the canonical flow in service_status.py:

    received -> in_progress -> done -> delivered
    (waiting_parts branches off in_progress; cancelled is terminal)

Parts are rows in ``service_parts``; ``services.parts_cost`` is their
cached sum, maintained in the same transaction as the part rows.
Total job cost = ``service_charges`` (labour) + ``parts_cost``.

Permission: ``create_service`` / ``update_service`` / ``manage_service``
(Service/Manager/Admin). When ``user_id`` is None the gate is skipped
-- the legacy desktop path (Step 11 UI passes the session user).
"""
import random
import sqlite3
import time
from datetime import datetime

from core.audit import record_audit
from core.money import quantize_bdt, to_db_money, to_decimal
from db import get_db
from service.service_status import (
    can_transition, normalize_status,
)
from utils import get_current_datetime

_NO_PERMISSION = {'success': False, 'message': 'এই কাজের অনুমতি নেই'}


def _unique_service_no():
    """Unique service no. (utils.generate_service_no is second-precision
    only, so two jobs in one second would collide)."""
    now = datetime.now()
    return (f"SRV-{now.strftime('%Y%m%d%H%M%S%f')}"
            f"{random.randint(0, 9999):04d}")


class _ServiceError(Exception):
    """Validation failure inside a transaction (rolls back)."""


class ServiceManager:
    """সার্ভিস অনুরোধ ম্যানেজমেন্ট"""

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
    def _audit(cursor, user_id, action, service_id, details):
        record_audit(cursor.connection, user_id, action, "service",
                     service_id, details)

    def _validate_part(self, part):
        if not isinstance(part, dict):
            raise _ServiceError('প্রতিটি যন্ত্রাংশে নাম, পরিমাণ ও দাম দিন')
        name = str(part.get('part_name') or part.get('name') or '').strip()
        qty = part.get('quantity')
        if not name:
            raise _ServiceError('যন্ত্রাংশের নাম প্রয়োজন')
        if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0:
            raise _ServiceError(f"যন্ত্রাংশ '{name}'-এর সঠিক পরিমাণ দিন")
        try:
            unit_cost = to_decimal(part.get('unit_cost', 0))
        except ValueError:
            raise _ServiceError(f"যন্ত্রাংশ '{name}'-এর সঠিক দাম দিন")
        if unit_cost < 0:
            raise _ServiceError(f"যন্ত্রাংশ '{name}'-এর দাম ঋণাত্মক হতে পারে না")
        return name, qty, quantize_bdt(unit_cost), quantize_bdt(unit_cost * qty)

    # -- create ------------------------------------------------------------
    def create_service(self, customer_id, product_id, issue_description,
                       service_charges=0, assigned_to=None, user_id=None,
                       parts=None, **kwargs):
        """Create a repair job. ``parts`` is a list of
        ``{'part_name', 'quantity', 'unit_cost'}``; their total becomes
        ``parts_cost``. Returns ``{'success', 'service_id', 'service_no',
        'parts_cost', 'total_cost'}``."""
        if not _valid_id(customer_id):
            return {'success': False, 'message': 'গ্রাহক প্রয়োজন'}
        if not issue_description or not str(issue_description).strip():
            return {'success': False, 'message': 'সমস্যার বিবরণ প্রয়োজন'}
        try:
            charges = quantize_bdt(service_charges)
        except ValueError:
            return {'success': False, 'message': 'সঠিক সার্ভিস চার্জ দিন'}
        if charges < 0:
            return {'success': False,
                    'message': 'সার্ভিস চার্জ ঋণাত্মক হতে পারে না'}
        if not self._allowed(user_id, 'create_service'):
            return _NO_PERMISSION
        customer = self.db.fetch_one(
            "SELECT id, is_active FROM customers WHERE id = ?",
            (customer_id,))
        if not customer:
            return {'success': False, 'message': 'গ্রাহক পাওয়া যায়নি'}
        if not customer['is_active']:
            return {'success': False, 'message': 'গ্রাহক নিষ্ক্রিয়'}
        if product_id is not None:
            product = self.db.fetch_one(
                "SELECT id, is_active FROM products WHERE id = ?",
                (product_id,))
            if not product:
                return {'success': False, 'message': 'পণ্য পাওয়া যায়নি'}
            if not product['is_active']:
                return {'success': False, 'message': 'পণ্য নিষ্ক্রিয়'}
        if assigned_to is not None:
            assignee = self.db.fetch_one(
                "SELECT id, is_active FROM users WHERE id = ?",
                (assigned_to,))
            if not assignee or not assignee['is_active']:
                return {'success': False,
                        'message': 'দায়িত্বপ্রাপ্ত কর্মী পাওয়া যায়নি'}
        validated_parts = []
        for part in parts or []:
            try:
                validated_parts.append(self._validate_part(part))
            except _ServiceError as exc:
                return {'success': False, 'message': str(exc)}
        parts_total = quantize_bdt(sum(
            (p[3] for p in validated_parts), to_decimal(0)))

        last_error = None
        for _attempt in range(5):
            service_no = _unique_service_no()
            try:
                with self.db.get_cursor() as cursor:
                    cursor.execute(
                        "INSERT INTO services (service_no, customer_id,"
                        " product_id, issue_description, service_charges,"
                        " parts_cost, status, assigned_to, created_at)"
                        " VALUES (?, ?, ?, ?, ?, ?, 'received', ?, ?)",
                        (service_no, customer_id, product_id,
                         str(issue_description).strip(), to_db_money(charges),
                         to_db_money(parts_total), assigned_to,
                         get_current_datetime()))
                    service_id = cursor.lastrowid
                    for name, qty, unit_cost, total in validated_parts:
                        cursor.execute(
                            "INSERT INTO service_parts (service_id, part_name,"
                            " quantity, unit_cost, total_cost)"
                            " VALUES (?, ?, ?, ?, ?)",
                            (service_id, name, qty, to_db_money(unit_cost),
                             to_db_money(total)))
                    self._audit(cursor, user_id, 'service.create', service_id,
                                {'service_no': service_no,
                                 'customer_id': customer_id,
                                 'product_id': product_id,
                                 'service_charges': str(charges),
                                 'parts_cost': str(parts_total)})
                return {'success': True, 'service_no': service_no,
                        'service_id': service_id,
                        'parts_cost': float(parts_total),
                        'total_cost': float(charges + parts_total)}
            except sqlite3.IntegrityError as exc:
                last_error = exc
                if 'services.service_no' in str(exc) \
                        or 'service_no' in str(exc):
                    time.sleep(0.001)
                    continue
                return {'success': False,
                        'message': f'সার্ভিস তৈরি করা যায়নি: {exc}'}
        return {'success': False,
                'message': f'সার্ভিস তৈরি করা যায়নি: {last_error}'}

    # -- reads -------------------------------------------------------------
    def get_service(self, service_id):
        """Get specific service details (with parts + total cost)."""
        row = self.db.fetch_one(
            "SELECT s.*, c.name as customer_name, p.name as product_name,"
            " u.full_name as assigned_user FROM services s"
            " LEFT JOIN customers c ON s.customer_id = c.id"
            " LEFT JOIN products p ON s.product_id = p.id"
            " LEFT JOIN users u ON s.assigned_to = u.id WHERE s.id = ?",
            (service_id,))
        if not row:
            return None
        result = dict(row)
        result['parts'] = self.get_parts(service_id)
        result['total_cost'] = float(
            to_decimal(result.get('service_charges') or 0)
            + to_decimal(result.get('parts_cost') or 0))
        return result

    def get_parts(self, service_id):
        return self.db.fetch_all(
            "SELECT * FROM service_parts WHERE service_id = ? ORDER BY id",
            (service_id,))

    def get_total_cost(self, service_id):
        service = self.get_service(service_id)
        if not service:
            return None
        return service['total_cost']

    def get_all_services(self, status=None):
        """Get all services or filtered by status (legacy names accepted)."""
        query = ("SELECT s.*, c.name as customer_name, p.name as product_name,"
                 " u.full_name as assigned_user FROM services s"
                 " LEFT JOIN customers c ON s.customer_id = c.id"
                 " LEFT JOIN products p ON s.product_id = p.id"
                 " LEFT JOIN users u ON s.assigned_to = u.id")
        params = []
        if status:
            canonical = normalize_status(status)
            if canonical is None:
                return []
            query += " WHERE s.status = ?"
            params.append(canonical)
        query += " ORDER BY s.created_at DESC"
        return self.db.fetch_all(query, params)

    def get_pending_services(self):
        """Jobs waiting to be started (received)."""
        return self.get_all_services('received')

    def get_completed_services(self):
        """Finished jobs (done or delivered)."""
        rows = self.get_all_services('done')
        rows.extend(self.get_all_services('delivered'))
        return sorted(rows, key=lambda r: r.get('created_at') or '',
                      reverse=True)

    # -- status flow ---------------------------------------------------------
    def update_service_status(self, service_id, status, user_id=None):
        """Move a job along the flow (illegal jumps are rejected)."""
        target = normalize_status(status)
        if target is None:
            return {'success': False, 'message': 'অজানা স্ট্যাটাস'}
        if not self._allowed(user_id, 'update_service'):
            return _NO_PERMISSION
        row = self.db.fetch_one(
            "SELECT id, status FROM services WHERE id = ?", (service_id,))
        if not row:
            return {'success': False, 'message': 'সার্ভিস পাওয়া যায়নি'}
        current = normalize_status(row['status']) or 'received'
        if target == current:
            return {'success': True, 'message': 'স্ট্যাটাস একই আছে'}
        if not can_transition(current, target):
            return {'success': False,
                    'message': f"'{current}' থেকে '{target}'-এ যাওয়া যায় না"}
        now = get_current_datetime()
        completed_at = now if target == 'done' else None
        delivered_at = now if target == 'delivered' else None
        with self.db.get_cursor() as cursor:
            if target == 'done':
                cursor.execute(
                    "UPDATE services SET status = ?, completed_at = ?"
                    " WHERE id = ?", (target, completed_at, service_id))
            elif target == 'delivered':
                cursor.execute(
                    "UPDATE services SET status = ?, delivered_at = ?"
                    " WHERE id = ?", (target, delivered_at, service_id))
            else:
                cursor.execute(
                    "UPDATE services SET status = ? WHERE id = ?",
                    (target, service_id))
            self._audit(cursor, user_id, 'service.status', service_id,
                        {'from': current, 'to': target})
        return {'success': True}

    def update_service_charges(self, service_id, charges, user_id=None):
        """Update service (labour) charges."""
        try:
            amount = quantize_bdt(charges)
        except ValueError:
            return {'success': False, 'message': 'সঠিক চার্জ দিন'}
        if amount < 0:
            return {'success': False,
                    'message': 'চার্জ ঋণাত্মক হতে পারে না'}
        if not self._allowed(user_id, 'update_service'):
            return _NO_PERMISSION
        with self.db.get_cursor() as cursor:
            cursor.execute(
                "UPDATE services SET service_charges = ? WHERE id = ?",
                (to_db_money(amount), service_id))
            if cursor.rowcount != 1:
                return {'success': False, 'message': 'সার্ভিস পাওয়া যায়নি'}
            self._audit(cursor, user_id, 'service.charges', service_id,
                        {'service_charges': str(amount)})
        return {'success': True}

    def assign_service(self, service_id, assigned_to, user_id=None):
        """Assign a job to a technician (received -> in_progress)."""
        if not self._allowed(user_id, 'update_service'):
            return _NO_PERMISSION
        assignee = self.db.fetch_one(
            "SELECT id, is_active FROM users WHERE id = ?", (assigned_to,))
        if not assignee or not assignee['is_active']:
            return {'success': False,
                    'message': 'দায়িত্বপ্রাপ্ত কর্মী পাওয়া যায়নি'}
        row = self.db.fetch_one(
            "SELECT id, status FROM services WHERE id = ?", (service_id,))
        if not row:
            return {'success': False, 'message': 'সার্ভিস পাওয়া যায়নি'}
        current = normalize_status(row['status']) or 'received'
        if current in ('done', 'delivered', 'cancelled'):
            return {'success': False,
                    'message': f"'{current}' অবস্থায় দায়িত্ব দেওয়া যায় না"}
        with self.db.get_cursor() as cursor:
            if current == 'received':
                cursor.execute(
                    "UPDATE services SET assigned_to = ?, status ="
                    " 'in_progress' WHERE id = ?",
                    (assigned_to, service_id))
            else:
                cursor.execute(
                    "UPDATE services SET assigned_to = ? WHERE id = ?",
                    (assigned_to, service_id))
            self._audit(cursor, user_id, 'service.assign', service_id,
                        {'assigned_to': assigned_to, 'from': current})
        return {'success': True}

    # -- parts ---------------------------------------------------------------
    def add_part(self, service_id, part_name, quantity, unit_cost,
                 user_id=None):
        """Add a part to an open job; parts_cost grows in the same txn."""
        if not self._allowed(user_id, 'update_service'):
            return _NO_PERMISSION
        try:
            name, qty, unit, total = self._validate_part(
                {'part_name': part_name, 'quantity': quantity,
                 'unit_cost': unit_cost})
        except _ServiceError as exc:
            return {'success': False, 'message': str(exc)}
        row = self.db.fetch_one(
            "SELECT id, status FROM services WHERE id = ?", (service_id,))
        if not row:
            return {'success': False, 'message': 'সার্ভিস পাওয়া যায়নি'}
        current = normalize_status(row['status']) or 'received'
        if current in ('done', 'delivered', 'cancelled'):
            return {'success': False,
                    'message': f"'{current}' অবস্থায় যন্ত্রাংশ যোগ করা যায় না"}
        with self.db.get_cursor() as cursor:
            cursor.execute(
                "INSERT INTO service_parts (service_id, part_name, quantity,"
                " unit_cost, total_cost) VALUES (?, ?, ?, ?, ?)",
                (service_id, name, qty, to_db_money(unit),
                 to_db_money(total)))
            cursor.execute(
                "UPDATE services SET parts_cost ="
                " COALESCE(parts_cost, 0) + ? WHERE id = ?",
                (to_db_money(total), service_id))
            part_id = cursor.lastrowid
            self._audit(cursor, user_id, 'service.part_add', service_id,
                        {'part_name': name, 'quantity': qty,
                         'total_cost': str(total)})
        return {'success': True, 'part_id': part_id,
                'total_cost': float(total)}

    # -- legacy aliases (old service_requests API, same services table) -----
    def create_service_request(self, customer_id, product_id,
                               issue_description, priority="medium",
                               user_id=None, **kwargs):
        return self.create_service(customer_id, product_id,
                                   issue_description, user_id=user_id,
                                   **kwargs)

    def get_all_service_requests(self):
        return self.get_all_services()

    def get_pending_requests(self):
        return self.get_pending_services()

    def close_service_request(self, request_id, resolution, user_id=None):
        """Legacy close: finish an open job (records resolution in audit)."""
        if not self._allowed(user_id, 'update_service'):
            return _NO_PERMISSION
        row = self.db.fetch_one(
            "SELECT id, status FROM services WHERE id = ?", (request_id,))
        if not row:
            return {'success': False, 'message': 'সার্ভিস পাওয়া যায়নি'}
        current = normalize_status(row['status']) or 'received'
        if current in ('done', 'delivered', 'cancelled'):
            return {'success': False,
                    'message': f"সার্ভিস ইতিমধ্যে '{current}'"}
        with self.db.get_cursor() as cursor:
            cursor.execute(
                "UPDATE services SET status = 'done', completed_at = ?"
                " WHERE id = ?", (get_current_datetime(), request_id))
            self._audit(cursor, user_id, 'service.close', request_id,
                        {'resolution': resolution, 'from': current})
        return {'success': True}


def _valid_id(value):
    return isinstance(value, int) and not isinstance(value, bool) \
        and value > 0


_service_manager = None

def get_service_manager():
    """সার্ভিস ম্যানেজার পান"""
    global _service_manager
    if _service_manager is None:
        _service_manager = ServiceManager()
    return _service_manager
