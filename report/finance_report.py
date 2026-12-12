"""Finance Reports — real figures computed from the local SQLite DB.

Profit definition (Step 6):
    revenue     = SUM(sales.total_amount) for non-cancelled sales in range
                  (total_amount already = items - discount + tax)
    cogs        = SUM(sale_items.quantity * products.purchase_price)
                  for those sales — the cost of the goods actually sold.
                  NOTE: purchase_price is the *current* cost price stored
                  on the product, not a historical cost at sale time, so
                  COGS is an approximation when cost prices changed.
    gross_profit = revenue - cogs
    net_profit  = gross_profit - expenses in range
    (Old code reported profit = revenue - expenses, ignoring COGS —
    that overstated profit. Old keys are kept: 'profit' is now the
    net profit and 'total_sales' the revenue.)

All money is summed exactly with :mod:`core.money` (Decimal, BDT 2dp)
and returned as floats for UI/JSON compatibility. Empty ranges return
zeros, never fake numbers. Dates are validated YYYY-MM-DD and compared
with DATE(created_at) so the end date is fully included (the old
``created_at BETWEEN '2026-01-01' AND '2026-01-31'`` string comparison
silently dropped the end day's sales).
"""
import logging
from datetime import datetime
from decimal import Decimal

from core.money import quantize_bdt, to_decimal
from db import get_db

logger = logging.getLogger(__name__)

# Sales that must not count as revenue: cancelled/void/refunded sales.
_EXCLUDED_SALE_STATUS = " AND (s.status IS NULL OR s.status NOT IN ('cancelled', 'void', 'refunded'))"


def _validate_range(start_date, end_date):
    try:
        start = datetime.strptime(str(start_date), "%Y-%m-%d").date()
        end = datetime.strptime(str(end_date), "%Y-%m-%d").date()
    except (ValueError, TypeError) as exc:
        raise ValueError("Dates must be YYYY-MM-DD") from exc
    if start > end:
        raise ValueError("start_date must not be after end_date")
    return start.isoformat(), end.isoformat()


def _money(value):
    return float(quantize_bdt(to_decimal(value)))


def _zero(row, key):
    return _money(row.get(key)) if row and row.get(key) is not None else 0.0


class FinanceReport:
    def __init__(self, db=None):
        self.db = db or get_db()

    # -- profit / loss ---------------------------------------------------
    def get_profit_loss_report(self, start_date, end_date):
        """Profit/loss for a date range, from real sales, COGS, expenses."""
        start_date, end_date = _validate_range(start_date, end_date)

        sales = self.db.fetch_one(
            "SELECT SUM(s.total_amount) AS revenue, "
            "SUM(s.paid_amount) AS paid, SUM(s.due_amount) AS due, "
            "SUM(s.discount) AS discount, SUM(s.tax) AS tax, "
            "COUNT(*) AS transactions "
            "FROM sales s "
            "WHERE DATE(s.created_at) BETWEEN ? AND ?"
            + _EXCLUDED_SALE_STATUS,
            (start_date, end_date),
        )
        cogs = self.db.fetch_one(
            "SELECT SUM(si.quantity * p.purchase_price) AS cogs "
            "FROM sale_items si "
            "JOIN sales s ON si.sale_id = s.id "
            "JOIN products p ON si.product_id = p.id "
            "WHERE DATE(s.created_at) BETWEEN ? AND ?"
            + _EXCLUDED_SALE_STATUS,
            (start_date, end_date),
        )
        expenses = self.db.fetch_one(
            "SELECT SUM(amount) AS total FROM expenses "
            "WHERE DATE(COALESCE(expense_date, created_at)) BETWEEN ? AND ?",
            (start_date, end_date),
        )

        revenue = to_decimal(sales.get("revenue") if sales else None)
        cogs_value = to_decimal(cogs.get("cogs") if cogs else None)
        expense_total = to_decimal(expenses.get("total") if expenses else None)
        gross_profit = quantize_bdt(revenue - cogs_value)
        net_profit = quantize_bdt(gross_profit - expense_total)

        return {
            # New, precise keys.
            "revenue": _money(revenue),
            "cogs": _money(cogs_value),
            "gross_profit": _money(gross_profit),
            "total_expenses": _money(expense_total),
            "net_profit": _money(net_profit),
            "profit_margin": _money(
                net_profit / revenue * 100) if revenue > 0 else 0.0,
            "transactions": int(sales.get("transactions") or 0) if sales else 0,
            "total_paid": _zero(sales, "paid"),
            "total_due": _zero(sales, "due"),
            "total_discount": _zero(sales, "discount"),
            "total_tax": _zero(sales, "tax"),
            # Legacy keys kept for existing callers (ui_reports.py):
            # 'profit' is the net profit; 'total_sales' is the revenue.
            "total_sales": _money(revenue),
            "profit": _money(net_profit),
        }

    def get_today_profit_loss(self):
        """Today's profit/loss."""
        today = datetime.now().strftime("%Y-%m-%d")
        return self.get_profit_loss_report(today, today)

    # -- expenses ---------------------------------------------------------
    def get_expense_report(self, start_date, end_date):
        """Expense report: rows + totals, grouped by category."""
        start_date, end_date = _validate_range(start_date, end_date)
        rows = self.db.fetch_all(
            "SELECT e.id, e.expense_no, e.description, e.amount, "
            "e.payment_method, DATE(COALESCE(e.expense_date, e.created_at)) "
            "AS expense_date, COALESCE(ec.name, 'Uncategorised') AS category "
            "FROM expenses e LEFT JOIN expense_categories ec "
            "ON e.category_id = ec.id "
            "WHERE DATE(COALESCE(e.expense_date, e.created_at)) "
            "BETWEEN ? AND ? ORDER BY e.expense_date DESC, e.id DESC",
            (start_date, end_date),
        )
        by_category = self.db.fetch_all(
            "SELECT COALESCE(ec.name, 'Uncategorised') AS category, "
            "COUNT(e.id) AS expense_count, SUM(e.amount) AS total "
            "FROM expenses e LEFT JOIN expense_categories ec "
            "ON e.category_id = ec.id "
            "WHERE DATE(COALESCE(e.expense_date, e.created_at)) "
            "BETWEEN ? AND ? GROUP BY e.category_id, ec.name "
            "ORDER BY total DESC",
            (start_date, end_date),
        )
        total = sum((to_decimal(r.get("amount")) for r in rows), Decimal("0"))
        return {
            "start_date": start_date,
            "end_date": end_date,
            "rows": rows,
            "by_category": [
                {"category": r["category"],
                 "count": int(r["expense_count"] or 0),
                 "total": _money(r["total"])} for r in by_category],
            "total_expenses": _money(total),
            "expense_count": len(rows),
        }

    def get_monthly_expense_breakdown(self, year, month):
        """Expense breakdown by category for one month.

        (Fixed: old code selected ``ec.category_name`` — the column is
        ``expense_categories.name`` — so this query always failed.)
        """
        query = """
            SELECT ec.name AS category, SUM(e.amount) AS total
            FROM expenses e
            LEFT JOIN expense_categories ec ON e.category_id = ec.id
            WHERE strftime('%Y', COALESCE(e.expense_date, e.created_at)) = ?
            AND strftime('%m', COALESCE(e.expense_date, e.created_at)) = ?
            GROUP BY e.category_id, ec.name
            ORDER BY total DESC
        """
        rows = self.db.fetch_all(query, (str(year), f"{int(month):02d}"))
        return [{"category": r["category"] or "Uncategorised",
                 "total": _money(r["total"])} for r in rows]

    def get_payment_method_breakdown(self, start_date, end_date):
        """Sales by payment method for a date range."""
        start_date, end_date = _validate_range(start_date, end_date)
        query = """
            SELECT payment_method, COUNT(*) AS transactions,
                   SUM(paid_amount) AS total
            FROM sales
            WHERE DATE(created_at) BETWEEN ? AND ?
            GROUP BY payment_method
            ORDER BY total DESC
        """
        rows = self.db.fetch_all(query, (start_date, end_date))
        return [{"payment_method": r["payment_method"],
                 "transactions": int(r["transactions"] or 0),
                 "total": _money(r["total"])} for r in rows]

    def get_revenue_summary(self, start_date, end_date):
        """Revenue summary for a date range (zeros on an empty range)."""
        start_date, end_date = _validate_range(start_date, end_date)
        query = """
            SELECT
                SUM(total_amount) AS total_revenue,
                SUM(discount) AS total_discount,
                SUM(tax) AS total_tax,
                SUM(paid_amount) AS total_paid,
                SUM(due_amount) AS total_due,
                COUNT(*) AS transaction_count
            FROM sales
            WHERE DATE(created_at) BETWEEN ? AND ?
        """
        result = self.db.fetch_one(query, (start_date, end_date))
        return {
            "total_revenue": _zero(result, "total_revenue"),
            "total_discount": _zero(result, "total_discount"),
            "total_tax": _zero(result, "total_tax"),
            "total_paid": _zero(result, "total_paid"),
            "total_due": _zero(result, "total_due"),
            "transaction_count": int(result.get("transaction_count") or 0)
            if result else 0,
        }


def get_profit_loss_report(start_date, end_date):
    """Generate profit/loss report"""
    report = FinanceReport()
    return report.get_profit_loss_report(start_date, end_date)
