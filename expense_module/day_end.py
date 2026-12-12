"""Day-end closing and real dashboard KPIs (Step 5).

Everything here is computed from the live tables -- no hardcoded or
demo numbers. A "day" is the *local* calendar date of ``sales.created_at``
(``date(created_at, 'localtime')``, the same convention the dashboard
screen already uses); expenses are matched on their plain ``expense_date``.

Money rules (documented here because the closing is a financial record):

* A sale counts for its day unless its status is ``cancelled`` / ``void`` /
  ``refunded``. ``total_sales`` is the gross invoiced amount (including
  any still-unpaid ``due_amount``); ``cash_sales`` / ``card_sales`` /
  ``mobile_sales`` / ``other_sales`` split the *paid* amount by the sale's
  single ``payment_method`` (the schema stores one method per sale, so a
  mixed cash+card sale is attributed wholly to its recorded method).
  Mobile wallets (bKash/Nagad/Rocket/``mobile``/``mobile_banking``) count
  as mobile; cheque/bank transfer/anything else paid counts as other.
* ``expected_cash = cash_sales - cash_expenses``. Expenses whose
  ``payment_method`` is NULL (legacy rows) or ``cash`` are cash-drawer
  outflows; card/mobile expenses do not touch the drawer. There is no
  opening-float tracking yet, so the expected figure is the *day's net
  cash movement*, not the drawer's absolute balance.
* ``profit = total_sales - cost_of_goods_sold - total_expenses`` where
  cost_of_goods_sold is ``SUM(sale_items.quantity *
  products.purchase_price)`` for the day's counted sales.
* ``difference = counted_cash - expected_cash``.

Closing rules: one row per day (``closing_date`` UNIQUE). A day whose
closing has ``status='closed'`` cannot be closed again -- it must first be
reopened (``reopen_day_end``), which flips the row to ``reopened`` and
writes an audit row; closing it again updates the same row with freshly
recomputed totals. Close/reopen require an acting user with the
``view_profit_report`` permission (Manager/Admin in the Step 4 matrix);
without a user the operation is refused.
"""
import logging
from datetime import date, datetime
from decimal import Decimal

from core.audit import record_audit
from core.money import quantize_bdt, to_decimal, to_db_money

logger = logging.getLogger(__name__)

_EXCLUDED_SALE_STATUSES = ("cancelled", "void", "refunded")
_MOBILE_METHODS = ("mobile_banking", "bkash", "nagad", "rocket", "mobile")

_MONEY_FIELDS = (
    "total_sales", "cash_sales", "card_sales", "mobile_sales",
    "other_sales", "due_amount", "total_expenses", "cash_expenses",
    "expected_cash", "counted_cash", "difference",
)

__all__ = [
    "DayEndManager",
    "compute_day_summary",
    "get_dashboard_kpis",
    "get_day_end_manager",
]


def _fail(message, error="validation"):
    return {"success": False, "message": message, "error": error}


def _validate_day(raw):
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return date.today().isoformat(), None
    if isinstance(raw, datetime):
        parsed = raw.date()
    elif isinstance(raw, date):
        parsed = raw
    else:
        try:
            parsed = datetime.strptime(str(raw).strip(), "%Y-%m-%d").date()
        except (ValueError, TypeError):
            return None, _fail("তারিখ YYYY-MM-DD আকারে দিন", "validation")
    if parsed > date.today():
        return None, _fail("ভবিষ্যতের তারিখের হিসাব বন্ধ করা যাবে না",
                           "validation")
    return parsed.isoformat(), None


def _sale_day_filter(qualifier):
    placeholders = ", ".join("?" for _ in _EXCLUDED_SALE_STATUSES)
    return (f"date({qualifier}.created_at, 'localtime') = ? AND "
            f"({qualifier}.status IS NULL OR "
            f"LOWER({qualifier}.status) NOT IN ({placeholders}))")


def _excluded_params():
    return list(_EXCLUDED_SALE_STATUSES)


def compute_day_summary(db, day):
    """Recompute a day's figures straight from sales/expenses (Decimals).

    ``day`` is a ``YYYY-MM-DD`` string. Returns a dict with Decimal money
    fields plus ``sales_count`` (int). Never raises for an empty day: an
    empty day is all zeros.
    """
    day, error = _validate_day(day)
    if error:
        raise ValueError(error["message"])
    sales = db.fetch_one(
        "SELECT COUNT(*) AS n,"
        " COALESCE(SUM(total_amount), 0) AS total_sales,"
        " COALESCE(SUM(due_amount), 0) AS due_total,"
        " COALESCE(SUM(CASE WHEN payment_method = 'cash' THEN paid_amount"
        "  ELSE 0 END), 0) AS cash_sales,"
        " COALESCE(SUM(CASE WHEN payment_method = 'card' THEN paid_amount"
        "  ELSE 0 END), 0) AS card_sales,"
        " COALESCE(SUM(CASE WHEN LOWER(payment_method) IN"
        "  ('mobile_banking', 'bkash', 'nagad', 'rocket', 'mobile')"
        "  THEN paid_amount ELSE 0 END), 0) AS mobile_sales,"
        " COALESCE(SUM(paid_amount), 0) AS paid_total"
        " FROM sales WHERE " + _sale_day_filter("sales"),
        (day, *_excluded_params()))
    if sales is None:  # pragma: no cover - defensive; fetch_one returns {}
        sales = {}
    cogs = db.fetch_one(
        "SELECT COALESCE(SUM(si.quantity * COALESCE(p.purchase_price, 0)), 0)"
        " AS cogs FROM sale_items si"
        " JOIN sales s ON s.id = si.sale_id"
        " LEFT JOIN products p ON p.id = si.product_id"
        " WHERE " + _sale_day_filter("s"),
        (day, *_excluded_params()))
    expenses = db.fetch_one(
        "SELECT COALESCE(SUM(amount), 0) AS total,"
        " COALESCE(SUM(CASE WHEN payment_method IS NULL"
        "  OR LOWER(payment_method) = 'cash' THEN amount ELSE 0 END), 0)"
        " AS cash_exp FROM expenses WHERE expense_date = ?",
        (day,))
    total_sales = quantize_bdt(to_decimal(sales.get("total_sales") or 0))
    cash_sales = quantize_bdt(to_decimal(sales.get("cash_sales") or 0))
    card_sales = quantize_bdt(to_decimal(sales.get("card_sales") or 0))
    mobile_sales = quantize_bdt(to_decimal(sales.get("mobile_sales") or 0))
    paid_total = quantize_bdt(to_decimal(sales.get("paid_total") or 0))
    other_sales = quantize_bdt(paid_total - cash_sales - card_sales
                               - mobile_sales)
    due_total = quantize_bdt(to_decimal(sales.get("due_total") or 0))
    total_expenses = quantize_bdt(to_decimal(
        (expenses or {}).get("total") or 0))
    cash_expenses = quantize_bdt(to_decimal(
        (expenses or {}).get("cash_exp") or 0))
    cogs_value = quantize_bdt(to_decimal((cogs or {}).get("cogs") or 0))
    return {
        "date": day,
        "sales_count": int(sales.get("n") or 0),
        "total_sales": total_sales,
        "cash_sales": cash_sales,
        "card_sales": card_sales,
        "mobile_sales": mobile_sales,
        "other_sales": other_sales,
        "due_amount": due_total,
        "total_expenses": total_expenses,
        "cash_expenses": cash_expenses,
        "expected_cash": quantize_bdt(cash_sales - cash_expenses),
        "cost_of_goods_sold": cogs_value,
        "profit": quantize_bdt(total_sales - cogs_value - total_expenses),
    }


def get_dashboard_kpis(db=None, day=None):
    """Real dashboard KPIs for one day (default today).

    All figures come from the live tables; an empty shop is genuine
    zeros, not a placeholder. ``due_total`` is the outstanding due across
    all counted (non-cancelled/void/refunded) sales, not just today's.
    """
    if db is None:
        from db import get_db
        db = get_db()
    day, error = _validate_day(day)
    if error:
        raise ValueError(error["message"])
    summary = compute_day_summary(db, day)
    due = db.fetch_one(
        "SELECT COALESCE(SUM(due_amount), 0) AS total FROM sales"
        " WHERE status IS NULL OR LOWER(status) NOT IN (?, ?, ?)",
        tuple(_EXCLUDED_SALE_STATUSES))
    low_stock = db.fetch_one(
        "SELECT COUNT(*) AS n FROM products WHERE is_active = 1"
        " AND stock_quantity <= low_stock_alert")
    return {
        "date": day,
        "today_sales": summary["total_sales"],
        "today_sales_count": summary["sales_count"],
        "today_cash_sales": summary["cash_sales"],
        "today_card_sales": summary["card_sales"],
        "today_mobile_sales": summary["mobile_sales"],
        "today_due": summary["due_amount"],
        "today_expenses": summary["total_expenses"],
        "today_profit": summary["profit"],
        "due_total": quantize_bdt(to_decimal(
            (due or {}).get("total") or 0)),
        "low_stock_count": int((low_stock or {}).get("n") or 0),
    }


class DayEndManager:
    def __init__(self, db=None, permission_manager=None,
                 abo_engine=None, abo_enqueue=True):
        self.db = db if db is not None else _default_db()
        self._permission_manager = permission_manager
        # Step 9 wiring: on a successful close, queue that day's ABO
        # summaries locally (enqueue only -- never sends, TEST mode /
        # connection_pending until owner-approved live). Injectable
        # for tests; ``abo_enqueue=False`` disables the hook.
        self._abo_engine = abo_engine
        self._abo_enqueue = abo_enqueue

    def _enqueue_abo_summaries(self, day):
        """Queue ABO summaries for the closed day. Never raises and
        never affects the closing result."""
        if not self._abo_enqueue:
            return {"success": False, "status": "disabled",
                    "message": "ABO summary queueing disabled"}
        try:
            from abo_integration.builder import enqueue_day_summaries
            return enqueue_day_summaries(self.db, day=day,
                                         engine=self._abo_engine)
        except Exception as exc:  # closing must never break on ABO
            logger.warning("ABO summary queueing failed for %s: %s",
                           day, exc)
            return {"success": False, "status": "error",
                    "message": "ABO summaries not queued: %s" % exc}

    # -- permissions -------------------------------------------------------
    def _can_close(self, user_id):
        if user_id is None:
            return False
        try:
            pm = self._permission_manager
            if pm is None:
                from auth.permissions import get_permission_manager
                pm = get_permission_manager()
                try:
                    pm.db = self.db
                except Exception:
                    pass
                self._permission_manager = pm
            return bool(pm.user_has_permission(user_id,
                                              "view_profit_report"))
        except Exception as exc:
            logger.warning("Day-end permission check failed: %s", exc)
            return False

    # -- closing rows --------------------------------------------------------
    @staticmethod
    def _shape(row):
        if not row:
            return None
        result = dict(row)
        for field in _MONEY_FIELDS:
            if field in result and result[field] is not None:
                result[field] = quantize_bdt(to_decimal(result[field]))
        return result

    def get_closing(self, day):
        day, error = _validate_day(day)
        if error:
            return None
        row = self.db.fetch_one(
            "SELECT * FROM day_end_closings WHERE closing_date = ?", (day,))
        return self._shape(row)

    def list_closings(self, start_date=None, end_date=None):
        conditions, params = [], []
        if start_date:
            conditions.append("closing_date >= ?")
            params.append(str(start_date))
        if end_date:
            conditions.append("closing_date <= ?")
            params.append(str(end_date))
        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
        rows = self.db.fetch_all(
            "SELECT * FROM day_end_closings " + where +
            " ORDER BY closing_date DESC", tuple(params))
        return [self._shape(row) for row in rows or []]

    def close_day_end(self, day, counted_cash, user_id, notes=None):
        """Close a day. Fails when already closed (reopen first), when the
        actor may not close, or when the counted cash is invalid."""
        if user_id is None:
            return _fail("দিন বন্ধ করতে কর্মীর ID লাগবে", "forbidden")
        if not self._can_close(user_id):
            return _fail("দিনের হিসাব বন্ধ করার অনুমতি নেই", "forbidden")
        day, error = _validate_day(day)
        if error:
            return error
        try:
            counted = quantize_bdt(to_decimal(counted_cash))
        except (ValueError, TypeError):
            return _fail("গোনা টাকার সঠিক পরিমাণ দিন", "validation")
        if counted < Decimal("0"):
            return _fail("গোনা টাকা ০-এর কম হতে পারে না", "validation")
        summary = compute_day_summary(self.db, day)
        difference = quantize_bdt(counted - summary["expected_cash"])
        existing = self.get_closing(day)
        if existing is not None and existing.get("status") == "closed":
            return _fail(
                f"{day} তারিখের হিসাব ইতিমধ্যে বন্ধ আছে — আবার বন্ধ করতে"
                " হলে আগে reopen করতে হবে", "already_closed")
        reopened = existing is not None and existing.get("status") == "reopened"
        values = (
            to_db_money(summary["total_sales"]), summary["sales_count"],
            to_db_money(summary["cash_sales"]),
            to_db_money(summary["card_sales"]),
            to_db_money(summary["mobile_sales"]),
            to_db_money(summary["other_sales"]),
            to_db_money(summary["due_amount"]),
            to_db_money(summary["total_expenses"]),
            to_db_money(summary["cash_expenses"]),
            to_db_money(summary["expected_cash"]),
            to_db_money(counted), to_db_money(difference),
        )
        try:
            if reopened:
                self.db.execute(
                    "UPDATE day_end_closings SET total_sales = ?,"
                    " sales_count = ?, cash_sales = ?, card_sales = ?,"
                    " mobile_sales = ?, other_sales = ?, due_amount = ?,"
                    " total_expenses = ?, cash_expenses = ?,"
                    " expected_cash = ?, counted_cash = ?, difference = ?,"
                    " status = 'closed', closed_by = ?, notes = ?"
                    " WHERE closing_date = ?",
                    values + (user_id, notes or "", day))
            else:
                self.db.execute(
                    "INSERT INTO day_end_closings (closing_date, total_sales,"
                    " sales_count, cash_sales, card_sales, mobile_sales,"
                    " other_sales, due_amount, total_expenses, cash_expenses,"
                    " expected_cash, counted_cash, difference, status,"
                    " closed_by, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?,"
                    " ?, ?, ?, ?, 'closed', ?, ?)",
                    (day,) + values + (user_id, notes or ""))
        except Exception as exc:
            logger.error("Failed to close day %s: %s", day, exc)
            return _fail("দিনের হিসাব বন্ধ করা যায়নি", "db_error")
        record_audit(self.db, user_id, "day_end_close", "day_end_closing",
                     day,
                     {"closing_date": day,
                      "total_sales": str(summary["total_sales"]),
                      "sales_count": summary["sales_count"],
                      "cash_sales": str(summary["cash_sales"]),
                      "card_sales": str(summary["card_sales"]),
                      "mobile_sales": str(summary["mobile_sales"]),
                      "due_amount": str(summary["due_amount"]),
                      "total_expenses": str(summary["total_expenses"]),
                      "expected_cash": str(summary["expected_cash"]),
                      "counted_cash": str(counted),
                      "difference": str(difference),
                      "reclosed_after_reopen": reopened})
        closing = self.get_closing(day)
        return {"success": True, "message": "দিনের হিসাব বন্ধ হয়েছে",
                "closing": closing, "summary": summary,
                "abo": self._enqueue_abo_summaries(day)}

    def reopen_day_end(self, day, user_id, reason=None):
        """Reopen a closed day so it can be corrected and closed again.
        Only a closed day can be reopened; the reopen is audited."""
        if user_id is None:
            return _fail("দিনের হিসাব খুলতে কর্মীর ID লাগবে", "forbidden")
        if not self._can_close(user_id):
            return _fail("দিনের হিসাব খোলার অনুমতি নেই", "forbidden")
        day, error = _validate_day(day)
        if error:
            return error
        existing = self.get_closing(day)
        if existing is None:
            return _fail(f"{day} তারিখের কোনো বন্ধ হিসাব নেই",
                         "not_found")
        if existing.get("status") != "closed":
            return _fail(f"{day} তারিখের হিসাব বন্ধ অবস্থায় নেই",
                         "not_closed")
        try:
            self.db.execute(
                "UPDATE day_end_closings SET status = 'reopened',"
                " reopened_at = CURRENT_TIMESTAMP, reopened_by = ?"
                " WHERE closing_date = ?",
                (user_id, day))
        except Exception as exc:
            logger.error("Failed to reopen day %s: %s", day, exc)
            return _fail("দিনের হিসাব খোলা যায়নি", "db_error")
        record_audit(self.db, user_id, "day_end_reopen", "day_end_closing",
                     day,
                     {"closing_date": day, "reason": reason or "",
                      "previous_counted_cash":
                          str(existing.get("counted_cash")),
                      "previous_difference":
                          str(existing.get("difference"))})
        return {"success": True, "message": "দিনের হিসাব আবার খোলা হয়েছে",
                "closing": self.get_closing(day)}

    def get_cash_reconciliation(self, day):
        """Cash reconciliation report data for a day: the recomputed
        summary, the closing if one exists, and the open/closed status."""
        day, error = _validate_day(day)
        if error:
            return {"success": False, "message": error["message"],
                    "error": error.get("error", "validation")}
        summary = compute_day_summary(self.db, day)
        closing = self.get_closing(day)
        status = (closing or {}).get("status") or "open"
        return {
            "success": True,
            "date": day,
            "status": status,
            "summary": summary,
            "closing": closing,
            "expected_cash": summary["expected_cash"],
            "counted_cash": (closing or {}).get("counted_cash"),
            "difference": (closing or {}).get("difference"),
            "cash_sales": summary["cash_sales"],
            "cash_expenses": summary["cash_expenses"],
        }


def _default_db():
    from db import get_db
    return get_db()


_day_end_manager = None


def get_day_end_manager():
    global _day_end_manager
    if _day_end_manager is None:
        _day_end_manager = DayEndManager()
    return _day_end_manager
