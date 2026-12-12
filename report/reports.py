"""Step 6 — one permission-gated entry point for all reports.

``ReportService`` builds every report from the local DB (no fake
numbers) and enforces the Step 4 RBAC vocabulary:

  * ``view_report``        — sales, stock, due, expense, service reports
  * ``view_profit_report`` — profit report (revenue - COGS - expenses)
  * ``export_report``      — PDF / Excel export of any report

When ``user_id`` is given, a missing permission raises
``PermissionError`` (fail closed). When ``user_id`` is None the caller
is trusted (the desktop reports screen is itself gated in
desktop_app.py: it requires view_report/export_report to open) — the
service never invents a user. ``permission_checker`` is injectable so
tests can pass a fake; by default it uses the real
``auth.permissions`` manager bound to the same DB.

Reports:
  sales   — date-range sales + summary (totals match the DB exactly)
  profit  — revenue - COGS - expenses (see report.finance_report)
  stock   — on-hand stock, value at sale/cost price, low/out of stock
  due     — unpaid balances (due_amount > 0), per customer and per sale
  expense — expenses by category + rows
  service — service jobs by status + charges
Chart data comes from :meth:`chart_series`: one real row per day
(revenue, COGS, expenses, net profit) for the UI/analytics charts.
"""
import logging
from datetime import datetime, timedelta
from decimal import Decimal

from core.money import quantize_bdt, to_decimal
from db import get_db
from report.excel_export import export_to_excel
from report.finance_report import FinanceReport, _validate_range
from report.pdf_export import export_to_pdf
from report.sales_report import SalesReport
from report.service_report import ServiceReport
from report.stock_report import StockReport

logger = logging.getLogger(__name__)

# Report kind -> permission needed to view it.
_REPORT_PERMISSIONS = {
    "sales": "view_report",
    "stock": "view_report",
    "due": "view_report",
    "expense": "view_report",
    "service": "view_report",
    "profit": "view_profit_report",
}

# Report kind -> export sheet/section titles.
_REPORT_TITLES = {
    "sales": "Sales Report",
    "profit": "Profit Report",
    "stock": "Stock Report",
    "due": "Due Report",
    "expense": "Expense Report",
    "service": "Service Report",
}


def _money(value):
    return float(quantize_bdt(to_decimal(value)))


class ReportService:
    def __init__(self, db=None, user_id=None, permission_checker=None):
        self.db = db or get_db()
        self.user_id = user_id
        self._checker = permission_checker or self._default_checker

    # -- permissions -------------------------------------------------------
    def _default_checker(self, user_id, permission):
        from auth.permissions import PermissionManager

        return PermissionManager(db=self.db).user_has_permission(
            user_id, permission)

    def _check(self, permission):
        """Raise PermissionError when a user is set and lacks ``permission``."""
        if self.user_id is None:
            return
        if not self._checker(self.user_id, permission):
            raise PermissionError(
                f"User {self.user_id} lacks permission '{permission}'")

    # -- reports -----------------------------------------------------------
    def sales_report(self, start_date, end_date):
        """Sales report for a date range: summary + rows, from the DB."""
        self._check("view_report")
        start_date, end_date = _validate_range(start_date, end_date)
        report = SalesReport(db=self.db)
        return {
            "kind": "sales",
            "title": _REPORT_TITLES["sales"],
            "start_date": start_date,
            "end_date": end_date,
            "summary": report.get_summary(start_date, end_date),
            "rows": report.get_range_report(start_date, end_date),
        }

    def profit_report(self, start_date, end_date):
        """Profit report: revenue - COGS - expenses (permission gated)."""
        self._check("view_profit_report")
        start_date, end_date = _validate_range(start_date, end_date)
        finance = FinanceReport(db=self.db)
        result = finance.get_profit_loss_report(start_date, end_date)
        result.update({
            "kind": "profit",
            "title": _REPORT_TITLES["profit"],
            "start_date": start_date,
            "end_date": end_date,
            "payment_breakdown": finance.get_payment_method_breakdown(
                start_date, end_date),
            "expense_breakdown": finance.get_expense_report(
                start_date, end_date)["by_category"],
            "note": ("COGS uses each product's current purchase_price, "
                     "not the historical cost at sale time."),
        })
        return result

    def stock_report(self):
        """Stock report: on-hand quantities and real values."""
        self._check("view_report")
        report = StockReport(db=self.db)
        return {
            "kind": "stock",
            "title": _REPORT_TITLES["stock"],
            "summary": report.get_stock_summary(),
            "rows": report.get_stock_value_report(),
            "low_stock": report.get_low_stock_items(),
            "out_of_stock": report.get_out_of_stock_items(),
        }

    def due_report(self, start_date=None, end_date=None):
        """Due (unpaid balance) report.

        Every sale with due_amount > 0, plus per-customer totals.
        Without a range, covers all open dues.
        """
        self._check("view_report")
        if start_date is None and end_date is None:
            start_date = "2000-01-01"
            end_date = datetime.now().strftime("%Y-%m-%d")
        start_date, end_date = _validate_range(start_date, end_date)
        rows = self.db.fetch_all(
            "SELECT s.id, s.invoice_no, s.total_amount, s.paid_amount, "
            "s.due_amount, s.payment_method, s.status, "
            "DATE(s.created_at) AS sale_date, "
            "COALESCE(c.name, 'Walk-in') AS customer_name, "
            "COALESCE(c.phone, '') AS customer_phone "
            "FROM sales s LEFT JOIN customers c ON s.customer_id = c.id "
            "WHERE s.due_amount > 0 AND DATE(s.created_at) BETWEEN ? AND ? "
            "ORDER BY s.created_at DESC",
            (start_date, end_date),
        )
        per_customer = self.db.fetch_all(
            "SELECT COALESCE(c.name, 'Walk-in') AS customer_name, "
            "COALESCE(c.phone, '') AS customer_phone, "
            "COUNT(*) AS due_sales, SUM(s.due_amount) AS total_due "
            "FROM sales s LEFT JOIN customers c ON s.customer_id = c.id "
            "WHERE s.due_amount > 0 AND DATE(s.created_at) BETWEEN ? AND ? "
            "GROUP BY s.customer_id, c.name, c.phone "
            "ORDER BY total_due DESC",
            (start_date, end_date),
        )
        total_due = sum((to_decimal(r.get("due_amount")) for r in rows),
                        Decimal("0"))
        return {
            "kind": "due",
            "title": _REPORT_TITLES["due"],
            "start_date": start_date,
            "end_date": end_date,
            "rows": rows,
            "per_customer": [
                {"customer_name": r["customer_name"],
                 "customer_phone": r["customer_phone"],
                 "due_sales": int(r["due_sales"] or 0),
                 "total_due": _money(r["total_due"])}
                for r in per_customer],
            "total_due": _money(total_due),
            "due_sale_count": len(rows),
        }

    def expense_report(self, start_date, end_date):
        """Expense report: rows + per-category totals."""
        self._check("view_report")
        start_date, end_date = _validate_range(start_date, end_date)
        result = FinanceReport(db=self.db).get_expense_report(
            start_date, end_date)
        result.update({"kind": "expense",
                       "title": _REPORT_TITLES["expense"]})
        return result

    def service_report(self, start_date, end_date):
        """Service report: summary + rows + per-technician performance."""
        self._check("view_report")
        start_date, end_date = _validate_range(start_date, end_date)
        report = ServiceReport(db=self.db)
        return {
            "kind": "service",
            "title": _REPORT_TITLES["service"],
            "start_date": start_date,
            "end_date": end_date,
            "summary": report.get_service_summary(start_date, end_date),
            "rows": report.get_service_report(start_date, end_date),
            "technicians": report.get_technician_performance(
                start_date, end_date),
        }

    # -- chart data (real, per-day series) ---------------------------------
    def chart_series(self, start_date, end_date):
        """One row per day in range: revenue, COGS, expenses, net profit.

        Days with no activity appear with zeros so charts never show
        invented or missing points.
        """
        self._check("view_report")
        start_date, end_date = _validate_range(start_date, end_date)
        revenue_rows = self.db.fetch_all(
            "SELECT DATE(s.created_at) AS day, "
            "SUM(s.total_amount) AS revenue, COUNT(*) AS sales_count "
            "FROM sales s WHERE DATE(s.created_at) BETWEEN ? AND ? "
            "AND (s.status IS NULL OR s.status NOT IN "
            "('cancelled', 'void', 'refunded')) "
            "GROUP BY DATE(s.created_at)",
            (start_date, end_date),
        )
        cogs_rows = self.db.fetch_all(
            "SELECT DATE(s.created_at) AS day, "
            "SUM(si.quantity * p.purchase_price) AS cogs "
            "FROM sale_items si JOIN sales s ON si.sale_id = s.id "
            "JOIN products p ON si.product_id = p.id "
            "WHERE DATE(s.created_at) BETWEEN ? AND ? "
            "AND (s.status IS NULL OR s.status NOT IN "
            "('cancelled', 'void', 'refunded')) "
            "GROUP BY DATE(s.created_at)",
            (start_date, end_date),
        )
        expense_rows = self.db.fetch_all(
            "SELECT DATE(COALESCE(expense_date, created_at)) AS day, "
            "SUM(amount) AS expenses FROM expenses "
            "WHERE DATE(COALESCE(expense_date, created_at)) BETWEEN ? AND ? "
            "GROUP BY DATE(COALESCE(expense_date, created_at))",
            (start_date, end_date),
        )
        by_day = {}
        for row in revenue_rows:
            by_day.setdefault(row["day"], {})["revenue"] = to_decimal(
                row.get("revenue"))
            by_day[row["day"]]["sales_count"] = int(row["sales_count"] or 0)
        for row in cogs_rows:
            by_day.setdefault(row["day"], {})["cogs"] = to_decimal(
                row.get("cogs"))
        for row in expense_rows:
            by_day.setdefault(row["day"], {})["expenses"] = to_decimal(
                row.get("expenses"))

        start = datetime.strptime(start_date, "%Y-%m-%d").date()
        end = datetime.strptime(end_date, "%Y-%m-%d").date()
        series = []
        day = start
        while day <= end:
            key = day.isoformat()
            values = by_day.get(key, {})
            revenue = values.get("revenue", Decimal("0"))
            cogs = values.get("cogs", Decimal("0"))
            expenses = values.get("expenses", Decimal("0"))
            series.append({
                "date": key,
                "revenue": _money(revenue),
                "cogs": _money(cogs),
                "expenses": _money(expenses),
                "net_profit": _money(revenue - cogs - expenses),
                "sales_count": values.get("sales_count", 0),
            })
            day += timedelta(days=1)
        return {"start_date": start_date, "end_date": end_date,
                "series": series}

    # -- export -------------------------------------------------------------
    def export_report(self, kind, start_date, end_date, fmt, path):
        """Export a report to real PDF or Excel (``fmt`` = 'pdf'/'xlsx').

        Requires ``export_report`` permission when a user is set.
        Returns the exporter result dict (success/path/pages-or-rows).
        """
        self._check("export_report")
        if kind not in _REPORT_PERMISSIONS:
            raise ValueError(f"Unknown report kind: {kind}")
        self._check(_REPORT_PERMISSIONS[kind])
        fmt = str(fmt).lower()
        if fmt not in ("pdf", "xlsx"):
            raise ValueError("fmt must be 'pdf' or 'xlsx'")

        if kind == "stock":
            report = self.stock_report()
            headers = ["ID", "Product", "Barcode", "Stock", "Sale Price",
                       "Purchase Price", "Stock Value (sale)",
                       "Stock Value (cost)"]
            rows = [[r["id"], r["name"], r.get("barcode") or "",
                     r["stock_quantity"], r["sale_price"],
                     r.get("purchase_price"), r.get("stock_value"),
                     r.get("stock_cost_value")] for r in report["rows"]]
            summary_lines = [
                f"Total products: {report['summary']['total_products']}",
                f"Stock value (sale price): "
                f"{report['summary']['stock_value_sale']:.2f}",
                f"Stock value (cost price): "
                f"{report['summary']['stock_value_cost']:.2f}",
                f"Out of stock: {report['summary']['out_of_stock']}",
                f"Low stock: {report['summary']['low_stock']}",
            ]
        else:
            start_date, end_date = _validate_range(start_date, end_date)
            if kind == "sales":
                report = self.sales_report(start_date, end_date)
                headers = ["Invoice", "Date", "Customer", "Total",
                           "Paid", "Due", "Discount", "Tax", "Method"]
                rows = [[r.get("invoice_no"), (r.get("created_at") or "")[:10],
                         r.get("customer_name") or "Walk-in",
                         r.get("total_amount"), r.get("paid_amount"),
                         r.get("due_amount"), r.get("discount"), r.get("tax"),
                         r.get("payment_method")]
                        for r in report["rows"]]
                s = report["summary"]
                summary_lines = [
                    f"Sales: {s['total_sales']}  Total: {s['total_amount']:.2f}  "
                    f"Paid: {s['total_paid']:.2f}  Due: {s['total_due']:.2f}  "
                    f"Discount: {s['total_discount']:.2f}  Tax: {s['total_tax']:.2f}",
                ]
            elif kind == "profit":
                report = self.profit_report(start_date, end_date)
                headers = ["Metric", "Amount (BDT)"]
                rows = [
                    ["Revenue", report["revenue"]],
                    ["Cost of goods sold (COGS)", report["cogs"]],
                    ["Gross profit", report["gross_profit"]],
                    ["Expenses", report["total_expenses"]],
                    ["Net profit", report["net_profit"]],
                    ["Profit margin %", report["profit_margin"]],
                    ["Transactions", report["transactions"]],
                    ["Total paid", report["total_paid"]],
                    ["Total due", report["total_due"]],
                ]
                summary_lines = [report["note"]]
            elif kind == "due":
                report = self.due_report(start_date, end_date)
                headers = ["Invoice", "Date", "Customer", "Phone",
                           "Total", "Paid", "Due"]
                rows = [[r["invoice_no"], r["sale_date"], r["customer_name"],
                         r["customer_phone"], r["total_amount"],
                         r["paid_amount"], r["due_amount"]]
                        for r in report["rows"]]
                summary_lines = [
                    f"Due sales: {report['due_sale_count']}  "
                    f"Total due: {report['total_due']:.2f}",
                ]
            elif kind == "expense":
                report = self.expense_report(start_date, end_date)
                headers = ["Expense No", "Date", "Category", "Description",
                           "Amount", "Method"]
                rows = [[r.get("expense_no"), r.get("expense_date"),
                         r.get("category"), r.get("description"),
                         r.get("amount"), r.get("payment_method")]
                        for r in report["rows"]]
                summary_lines = [
                    f"Expenses: {report['expense_count']}  "
                    f"Total: {report['total_expenses']:.2f}",
                ]
            else:  # service
                report = self.service_report(start_date, end_date)
                headers = ["Service No", "Date", "Customer", "Product",
                           "Status", "Charges"]
                rows = [[r.get("service_no"), (r.get("created_at") or "")[:10],
                         r.get("customer_name") or "",
                         r.get("product_name") or "",
                         r.get("status"), r.get("service_charges")]
                        for r in report["rows"]]
                s = report["summary"]
                summary_lines = [
                    f"Total: {s['total_services']}  Pending: {s['pending']}  "
                    f"In progress: {s['in_progress']}  "
                    f"Completed: {s['completed']}  "
                    f"Revenue: {s['total_revenue']:.2f}",
                ]

        title = (f"{_REPORT_TITLES[kind]}"
                 + (f" ({start_date} to {end_date})"
                    if kind != "stock" else ""))
        if fmt == "pdf":
            sections = [
                {"heading": "Summary", "headers": [], "rows": [],
                 "lines": summary_lines},
                {"heading": "Details", "headers": headers, "rows": rows},
            ]
            return export_to_pdf({"title": title, "sections": sections}, path,
                                 title=title)
        return export_to_excel({"title": title, "headers": headers,
                                "rows": rows,
                                "sheets": {"Summary": [
                                    {"Line": line} for line in summary_lines],
                                    "Details": [dict(zip(headers, row))
                                                for row in rows]}},
                               path, title=title)
