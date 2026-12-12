"""SmartShop POS - Expense Management (Step 5, real implementation).

Expense CRUD against the live ``expenses`` / ``expense_categories`` tables:

* amounts are exact :class:`decimal.Decimal` (BDT, 2dp) via
  :mod:`core.money`; only ``float(quantized)`` is persisted to the legacy
  REAL column, and every row returned to callers carries a Decimal again;
* ``category`` must be an existing category (id or name) -- an unknown
  category is rejected, never stored as a NULL ``category_id``;
* ``expense_date`` must be a real ``YYYY-MM-DD`` date and not in the future;
* ``expense_no`` is unique (``EXP-YYYYMMDDHHMMSS`` with a ``-2``/``-3``...
  suffix on a same-second collision);
* every create/update/delete is written to the audit log (``core.audit``)
  with the acting user; mutations are permission-gated when a ``user_id``
  is supplied (``create_expense`` / ``update_expense`` / ``delete_expense``;
  a missing ``user_id`` means the legacy no-actor UI path, which cannot be
  checked and is audited with ``user_id=None``).

Legacy callers keep working: ``create_expense(category, amount,
description='', expense_date=None)`` still has the same positional shape,
and ``get_all_expenses()`` / ``get_monthly_expenses(year, month)`` keep
their old names. Rows now also carry ``category`` (the category *name*,
which the UI table expects) and ``category_name``.
"""
import logging
from datetime import date, datetime
from decimal import Decimal

from core.audit import record_audit
from core.money import quantize_bdt, to_decimal, to_db_money

logger = logging.getLogger(__name__)

# Canonical payment methods stored on expenses. Mobile-wallet aliases are
# normalised to ``mobile_banking`` so cash reconciliation can tell cash
# drawer outflows apart from card/mobile ones. A NULL payment_method on a
# legacy row is treated as cash (historical drawer outflows).
_PAYMENT_METHOD_ALIASES = {
    "cash": "cash",
    "নগদ": "cash",
    "card": "card",
    "কার্ড": "card",
    "mobile_banking": "mobile_banking",
    "mobile": "mobile_banking",
    "bkash": "mobile_banking",
    "nagad": "mobile_banking",
    "rocket": "mobile_banking",
    "bank_transfer": "bank_transfer",
    "cheque": "cheque",
    "check": "cheque",
}

__all__ = [
    "ExpenseManager",
    "get_expense_manager",
    "get_all_categories",
    "normalize_payment_method",
]

_MONEY_FIELDS = ("amount",)


def normalize_payment_method(value):
    """Canonical payment method string, or None when unknown/empty."""
    if value is None:
        return None
    key = str(value).strip().lower()
    if not key:
        return None
    return _PAYMENT_METHOD_ALIASES.get(key)


def _fail(message, error="validation"):
    return {"success": False, "message": message, "error": error}


class ExpenseManager:
    def __init__(self, db=None, permission_manager=None):
        self.db = db if db is not None else _default_db()
        self._permission_manager = permission_manager

    # -- permissions -------------------------------------------------------
    def _require_permission(self, user_id, permission):
        """True when allowed. ``user_id=None`` = legacy no-actor path: the
        check cannot run, so it is allowed but audited with no actor."""
        if user_id is None:
            return True
        try:
            pm = self._permission_manager
            if pm is None:
                from auth.permissions import get_permission_manager
                pm = get_permission_manager()
                # Point the shared manager at this DB when it was built
                # for a different one (tests inject a temp DB).
                try:
                    pm.db = self.db
                except Exception:
                    pass
                self._permission_manager = pm
            return bool(pm.user_has_permission(user_id, permission))
        except Exception as exc:  # fail closed on a permission error
            logger.warning("Expense permission check failed: %s", exc)
            return False

    # -- categories ----------------------------------------------------------
    def get_all_categories(self):
        rows = self.db.fetch_all(
            "SELECT id, name, description, created_at FROM expense_categories"
            " ORDER BY name")
        return [dict(row) for row in rows or []]

    def get_category(self, category):
        """Resolve a category id or name to its row, or None."""
        if category is None or (isinstance(category, str)
                                and not category.strip()):
            return None
        if isinstance(category, int) or (
                isinstance(category, str) and category.strip().isdigit()):
            row = self.db.fetch_one(
                "SELECT id, name, description FROM expense_categories"
                " WHERE id = ?", (int(category),))
        else:
            row = self.db.fetch_one(
                "SELECT id, name, description FROM expense_categories"
                " WHERE LOWER(name) = LOWER(?)", (str(category).strip(),))
        return dict(row) if row else None

    def create_category(self, name, description="", user_id=None):
        name = str(name or "").strip()
        if not name:
            return _fail("ক্যাটাগরির নাম দিন", "validation")
        if not self._require_permission(user_id, "create_expense"):
            return _fail("এই কাজের অনুমতি নেই", "forbidden")
        if self.get_category(name):
            return _fail(f"'{name}' ক্যাটাগরি ইতিমধ্যে আছে", "duplicate")
        try:
            category_id = self.db.execute(
                "INSERT INTO expense_categories (name, description)"
                " VALUES (?, ?)", (name, description or ""))
        except Exception as exc:
            logger.error("Failed to create expense category: %s", exc)
            return _fail("ক্যাটাগরি সংরক্ষণ করা যায়নি", "db_error")
        record_audit(self.db, user_id, "expense_category_create",
                     "expense_category", str(category_id),
                     {"name": name})
        return {"success": True, "category_id": category_id,
                "category": self.get_category(category_id)}

    # -- validation ----------------------------------------------------------
    @staticmethod
    def _validate_amount(raw):
        try:
            amount = quantize_bdt(to_decimal(raw))
        except (ValueError, TypeError):
            return None, _fail("সঠিক পরিমাণ দিন (যেমন ৫০০ বা 500.50)",
                               "validation")
        if amount <= Decimal("0"):
            return None, _fail("খরচের পরিমাণ ০-এর বেশি হতে হবে", "validation")
        return amount, None

    @staticmethod
    def _validate_date(raw):
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            return date.today().isoformat(), None
        if isinstance(raw, datetime):
            parsed = raw.date()
        elif isinstance(raw, date):
            parsed = raw
        else:
            try:
                parsed = datetime.strptime(str(raw).strip(),
                                           "%Y-%m-%d").date()
            except (ValueError, TypeError):
                return None, _fail("তারিখ YYYY-MM-DD আকারে দিন",
                                   "validation")
        if parsed > date.today():
            return None, _fail("ভবিষ্যতের তারিখে খরচ লেখা যাবে না",
                               "validation")
        return parsed.isoformat(), None

    def _unique_expense_no(self):
        base = "EXP-" + datetime.now().strftime("%Y%m%d%H%M%S")
        candidate = base
        suffix = 2
        while self.db.fetch_one(
                "SELECT id FROM expenses WHERE expense_no = ?",
                (candidate,)):
            candidate = f"{base}-{suffix}"
            suffix += 1
        return candidate

    # -- row shaping ---------------------------------------------------------
    @staticmethod
    def _shape(row):
        if not row:
            return None
        result = dict(row)
        for field in _MONEY_FIELDS:
            if field in result and result[field] is not None:
                result[field] = quantize_bdt(to_decimal(result[field]))
        # The UI table (and old callers) expect a 'category' name.
        result["category"] = result.get("category_name")
        return result

    _LIST_SQL = (
        "SELECT e.id, e.expense_no, e.category_id, "
        "ec.name AS category_name, e.description, e.amount, "
        "e.payment_method, e.user_id, u.full_name AS user_name, "
        "e.expense_date, e.created_at FROM expenses e "
        "LEFT JOIN expense_categories ec ON ec.id = e.category_id "
        "LEFT JOIN users u ON u.id = e.user_id "
    )

    # -- create ---------------------------------------------------------------
    def create_expense(self, category, amount, description="",
                       expense_date=None, payment_method="cash",
                       user_id=None):
        if not self._require_permission(user_id, "create_expense"):
            return _fail("খরচ যোগ করার অনুমতি নেই", "forbidden")
        cat = self.get_category(category)
        if cat is None:
            return _fail(f"'{category}' নামে কোনো খরচের ক্যাটাগরি নেই",
                         "unknown_category")
        amount_dec, error = self._validate_amount(amount)
        if error:
            return error
        day, error = self._validate_date(expense_date)
        if error:
            return error
        method = normalize_payment_method(payment_method)
        if method is None:
            return _fail("সঠিক পেমেন্ট মাধ্যম দিন (নগদ/কার্ড/মোবাইল)",
                         "validation")
        description = str(description or "").strip()
        if not description:
            return _fail("খরচের বিবরণ দিন", "validation")
        expense_no = self._unique_expense_no()
        try:
            expense_id = self.db.execute(
                "INSERT INTO expenses (expense_no, category_id, description,"
                " amount, payment_method, user_id, expense_date)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (expense_no, cat["id"], description, to_db_money(amount_dec),
                 method, user_id, day))
        except Exception as exc:
            logger.error("Failed to create expense: %s", exc)
            return _fail("খরচ সংরক্ষণ করা যায়নি", "db_error")
        record_audit(self.db, user_id, "expense_create", "expense",
                     str(expense_id),
                     {"expense_no": expense_no, "category": cat["name"],
                      "amount": str(amount_dec), "expense_date": day,
                      "payment_method": method})
        return {"success": True, "message": "খরচ যুক্ত হয়েছে",
                "expense_id": expense_id, "expense_no": expense_no,
                "expense": self.get_expense(expense_id)}

    # -- read ------------------------------------------------------------------
    def get_expense(self, expense_id):
        row = self.db.fetch_one(self._LIST_SQL + "WHERE e.id = ?",
                                (expense_id,))
        return self._shape(row)

    def get_all_expenses(self, limit=500):
        rows = self.db.fetch_all(
            self._LIST_SQL + "ORDER BY e.expense_date DESC, e.id DESC LIMIT ?",
            (limit,))
        return [self._shape(row) for row in rows or []]

    def list_expenses(self, start_date=None, end_date=None, category=None,
                      user_id=None):
        """Expenses in a date range (inclusive, YYYY-MM-DD). ``category``
        filters by category id or name. ``user_id`` is the *actor* for a
        permission check when supplied; it does not filter by owner."""
        if user_id is not None and not self._require_permission(
                user_id, "view_expense"):
            return []
        conditions, params = [], []
        if start_date:
            conditions.append("e.expense_date >= ?")
            params.append(str(start_date))
        if end_date:
            conditions.append("e.expense_date <= ?")
            params.append(str(end_date))
        if category is not None:
            cat = self.get_category(category)
            if cat is None:
                return []
            conditions.append("e.category_id = ?")
            params.append(cat["id"])
        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        rows = self.db.fetch_all(
            self._LIST_SQL + where + " ORDER BY e.expense_date DESC, e.id DESC",
            tuple(params))
        return [self._shape(row) for row in rows or []]

    def get_total_expenses(self, start_date, end_date):
        row = self.db.fetch_one(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses"
            " WHERE expense_date BETWEEN ? AND ?",
            (str(start_date), str(end_date)))
        return quantize_bdt(to_decimal(row["total"] if row else 0))

    def get_expenses_by_category(self, start_date, end_date):
        rows = self.db.fetch_all(
            "SELECT ec.name AS category, COALESCE(SUM(e.amount), 0) AS total"
            " FROM expenses e LEFT JOIN expense_categories ec"
            " ON ec.id = e.category_id"
            " WHERE e.expense_date BETWEEN ? AND ?"
            " GROUP BY e.category_id, ec.name ORDER BY total DESC",
            (str(start_date), str(end_date)))
        return [{"category": r["category"],
                 "total": quantize_bdt(to_decimal(r["total"]))}
                for r in rows or []]

    def get_monthly_expenses(self, year, month):
        row = self.db.fetch_one(
            "SELECT COALESCE(SUM(amount), 0) as total FROM expenses"
            " WHERE strftime('%Y', expense_date) = ?"
            " AND strftime('%m', expense_date) = ?",
            (str(year), f"{int(month):02d}"))
        return quantize_bdt(to_decimal(row["total"] if row else 0))

    # -- update / delete -------------------------------------------------------
    def update_expense(self, expense_id, user_id=None, **fields):
        if not self._require_permission(user_id, "update_expense"):
            return _fail("খরচ বদলানোর অনুমতি নেই", "forbidden")
        current = self.get_expense(expense_id)
        if current is None:
            return _fail("খরচটি পাওয়া যায়নি", "not_found")
        updates, audit_changes = {}, {}
        if "category" in fields and fields["category"] is not None:
            cat = self.get_category(fields["category"])
            if cat is None:
                return _fail(f"'{fields['category']}' নামে কোনো খরচের"
                             " ক্যাটাগরি নেই", "unknown_category")
            updates["category_id"] = cat["id"]
            audit_changes["category"] = cat["name"]
        if "amount" in fields and fields["amount"] is not None:
            amount_dec, error = self._validate_amount(fields["amount"])
            if error:
                return error
            updates["amount"] = to_db_money(amount_dec)
            audit_changes["amount"] = str(amount_dec)
        if "description" in fields and fields["description"] is not None:
            description = str(fields["description"]).strip()
            if not description:
                return _fail("খরচের বিবরণ দিন", "validation")
            updates["description"] = description
            audit_changes["description"] = description
        if "expense_date" in fields and fields["expense_date"] is not None:
            day, error = self._validate_date(fields["expense_date"])
            if error:
                return error
            updates["expense_date"] = day
            audit_changes["expense_date"] = day
        if "payment_method" in fields and fields["payment_method"] is not None:
            method = normalize_payment_method(fields["payment_method"])
            if method is None:
                return _fail("সঠিক পেমেন্ট মাধ্যম দিন (নগদ/কার্ড/মোবাইল)",
                             "validation")
            updates["payment_method"] = method
            audit_changes["payment_method"] = method
        if not updates:
            return _fail("বদলানোর মতো কিছু দেওয়া হয়নি", "validation")
        assignments = ", ".join(f"{key} = ?" for key in updates)
        try:
            self.db.execute(
                f"UPDATE expenses SET {assignments} WHERE id = ?",
                tuple(updates.values()) + (expense_id,))
        except Exception as exc:
            logger.error("Failed to update expense %s: %s", expense_id, exc)
            return _fail("খরচ বদলানো যায়নি", "db_error")
        record_audit(self.db, user_id, "expense_update", "expense",
                     str(expense_id), audit_changes)
        return {"success": True, "message": "খরচ বদলানো হয়েছে",
                "expense": self.get_expense(expense_id)}

    def delete_expense(self, expense_id, user_id=None):
        if not self._require_permission(user_id, "delete_expense"):
            return _fail("খরচ মোছার অনুমতি নেই", "forbidden")
        current = self.get_expense(expense_id)
        if current is None:
            return _fail("খরচটি পাওয়া যায়নি", "not_found")
        try:
            self.db.execute("DELETE FROM expenses WHERE id = ?",
                            (expense_id,))
        except Exception as exc:
            logger.error("Failed to delete expense %s: %s", expense_id, exc)
            return _fail("খরচ মোছা যায়নি", "db_error")
        record_audit(self.db, user_id, "expense_delete", "expense",
                     str(expense_id),
                     {"expense_no": current.get("expense_no"),
                      "category": current.get("category"),
                      "amount": str(current.get("amount")),
                      "expense_date": current.get("expense_date")})
        return {"success": True, "message": "খরচ মোছা হয়েছে"}


def _default_db():
    from db import get_db
    return get_db()


_expense_manager = None


def get_expense_manager():
    global _expense_manager
    if _expense_manager is None:
        _expense_manager = ExpenseManager()
    return _expense_manager


# Backwards-compatible module-level category helper (was the only API in
# expense_category.py alongside this manager).
def get_all_categories():
    return get_expense_manager().get_all_categories()
