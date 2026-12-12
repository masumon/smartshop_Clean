"""Step 6 reports/analytics + PDF/Excel tests: every figure is checked
against a seeded temporary DB — no fake numbers, no real DB touched.

Seed (dates relative to today so the suite is date-proof):
  products: P1 cost 60/sale 100 stock 10 alert 5
            P2 cost 200/sale 300 stock 3 alert 5 (low stock)
            P3 cost 50/sale 80 stock 0 (out of stock)
  sales in range d2..d0 (d0=today, d1=today-1, d2=today-2):
    S1 d2: P1x2 + P2x1 = 500 -50 disc +20 tax = 470, paid 400, due 70 (C1)
    S2 d1: P1x1 + P3x2 = 260 +10 tax = 270, paid 270, due 0 (C1)
    S3 d0: P2x1 = 300, paid 100, due 200 (C2)
    S4 d-40: P1x1 = 100 (outside range, must be excluded)
  => revenue 1040, paid 770, due 270, discount 50, tax 30, count 3
     COGS 680 (320+160+200), gross 360
  expenses in range: Rent 5000 (d2), Utilities 800 (d1); Salary 3000 (d-40)
  => net profit 360 - 5800 = -5440
  services: pending 500 (d2), completed 1200 (d1), in_progress 0 (d0),
            cancelled 300 (d1) => total revenue 2000

Run: ENVIRONMENT=development python -m unittest test_step6_reports -v
"""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

os.environ.setdefault("ENVIRONMENT", "development")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

D0 = date.today()
D1 = D0 - timedelta(days=1)
D2 = D0 - timedelta(days=2)
D_OLD = D0 - timedelta(days=40)
START = D2.isoformat()
END = D0.isoformat()
EMPTY_START, EMPTY_END = "2030-01-01", "2030-01-31"


def make_db(path):
    from db import DatabaseManager

    with mock.patch.dict(os.environ):
        os.environ.pop("ADMIN_PASSWORD", None)
        return DatabaseManager(db_path=path)


class TempDbTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test.db"
        self.db = make_db(self.db_path)
        self.outdir = Path(self._tmp.name) / "out"
        self.outdir.mkdir()
        self._seed()

    def tearDown(self):
        self.db.close()
        self._tmp.cleanup()

    # -- seed ------------------------------------------------------------
    def _seed(self):
        db = self.db
        # Roles: Admin (id 1, 'all') is seeded by init_database.
        db.execute("INSERT INTO roles (id, name, description, permissions)"
                   " VALUES (2, 'Manager', '', "
                   "'view_report,export_report,view_profit_report')")
        db.execute("INSERT INTO roles (id, name, description, permissions)"
                   " VALUES (3, 'Cashier', '', 'create_sale,read_sale,list_sales')")
        db.execute("INSERT INTO roles (id, name, description, permissions)"
                   " VALUES (4, 'Viewer', '', 'view_report')")
        for uid, username, role_id in (
                (1, "admin", 1), (2, "manager", 2),
                (3, "cashier", 3), (4, "viewer", 4)):
            db.execute(
                "INSERT INTO users (id, username, password, full_name, role_id)"
                " VALUES (?, ?, 'x', ?, ?)",
                (uid, username, username.title(), role_id))
        self.admin_id, self.manager_id = 1, 2
        self.cashier_id, self.viewer_id = 3, 4

        db.execute("INSERT INTO customers (id, name, phone) VALUES (1, 'C One', '01711111111')")
        db.execute("INSERT INTO customers (id, name, phone) VALUES (2, 'C Two', '01722222222')")
        for pid, name, cost, price, stock, alert in (
                (1, "P1", 60, 100, 10, 5),
                (2, "P2", 200, 300, 3, 5),
                (3, "P3", 50, 80, 0, 5)):
            db.execute(
                "INSERT INTO products (id, name, purchase_price, sale_price,"
                " stock_quantity, low_stock_alert) VALUES (?, ?, ?, ?, ?, ?)",
                (pid, name, cost, price, stock, alert))

        sales = [
            # id, invoice, customer, total, discount, tax, paid, due, method, date
            (1, "INV-1", 1, 470, 50, 20, 400, 70, "cash", D2),
            (2, "INV-2", 1, 270, 0, 10, 270, 0, "bkash", D1),
            (3, "INV-3", 2, 300, 0, 0, 100, 200, "cash", D0),
            (4, "INV-4", 1, 100, 0, 0, 100, 0, "cash", D_OLD),
        ]
        for sid, inv, cust, total, disc, tax, paid, due, method, day in sales:
            db.execute(
                "INSERT INTO sales (id, invoice_no, customer_id, user_id,"
                " total_amount, discount, tax, paid_amount, due_amount,"
                " payment_method, created_at)"
                " VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?, ?)",
                (sid, inv, cust, total, disc, tax, paid, due, method,
                 f"{day.isoformat()} 10:00:00"))
        items = [
            (1, 1, 2, 100, 200), (1, 2, 1, 300, 300),
            (2, 1, 1, 100, 100), (2, 3, 2, 80, 160),
            (3, 2, 1, 300, 300),
            (4, 1, 1, 100, 100),
        ]
        for sale_id, product_id, qty, unit, total in items:
            db.execute(
                "INSERT INTO sale_items (sale_id, product_id, quantity,"
                " unit_price, total_price) VALUES (?, ?, ?, ?, ?)",
                (sale_id, product_id, qty, unit, total))

        rent = db.fetch_one("SELECT id FROM expense_categories WHERE name='Rent'")
        util = db.fetch_one("SELECT id FROM expense_categories WHERE name='Utilities'")
        sal = db.fetch_one("SELECT id FROM expense_categories WHERE name='Salary'")
        for no, cat, desc, amount, day in (
                ("EXP-1", rent["id"], "Shop rent", 5000, D2),
                ("EXP-2", util["id"], "Electricity", 800, D1),
                ("EXP-3", sal["id"], "Staff salary", 3000, D_OLD)):
            db.execute(
                "INSERT INTO expenses (expense_no, category_id, description,"
                " amount, expense_date, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (no, cat, desc, amount, day.isoformat(),
                 f"{day.isoformat()} 09:00:00"))

        for no, cust, prod, issue, charges, status, tech, day, done in (
                ("SV-1", 1, 1, "Screen", 500, "pending", 1, D2, None),
                ("SV-2", 2, 2, "Battery", 1200, "completed", 1, D1, D1),
                ("SV-3", 1, 3, "Button", 0, "in_progress", 2, D0, None),
                ("SV-4", 2, 1, "Speaker", 300, "cancelled", None, D1, None)):
            db.execute(
                "INSERT INTO services (service_no, customer_id, product_id,"
                " issue_description, service_charges, status, assigned_to,"
                " created_at, completed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (no, cust, prod, issue, charges, status, tech,
                 f"{day.isoformat()} 11:00:00",
                 f"{done.isoformat()} 12:00:00" if done else None))


class TestSalesReport(TempDbTestCase):
    def test_summary_matches_seeded_db(self):
        from report.sales_report import SalesReport

        summary = SalesReport(db=self.db).get_summary(START, END)
        self.assertEqual(summary["total_sales"], 3)
        self.assertAlmostEqual(summary["total_amount"], 1040.0)
        self.assertAlmostEqual(summary["total_paid"], 770.0)
        self.assertAlmostEqual(summary["total_due"], 270.0)
        self.assertAlmostEqual(summary["total_discount"], 50.0)
        self.assertAlmostEqual(summary["total_tax"], 30.0)
        self.assertAlmostEqual(summary["avg_sale"], 1040.0 / 3, places=2)

    def test_range_rows_exclude_old_sale(self):
        from report.sales_report import SalesReport

        rows = SalesReport(db=self.db).get_range_report(START, END)
        self.assertEqual([r["invoice_no"] for r in rows],
                         ["INV-3", "INV-2", "INV-1"])

    def test_empty_range_is_zero_not_fake(self):
        from report.sales_report import SalesReport

        summary = SalesReport(db=self.db).get_summary(EMPTY_START, EMPTY_END)
        self.assertEqual(summary["total_sales"], 0)
        for key in ("total_amount", "total_paid", "total_due",
                    "total_discount", "total_tax", "avg_sale"):
            self.assertEqual(summary[key], 0.0, key)
        self.assertEqual(
            SalesReport(db=self.db).get_range_report(EMPTY_START, EMPTY_END), [])

    def test_bad_dates_rejected(self):
        from report.sales_report import SalesReport

        report = SalesReport(db=self.db)
        with self.assertRaises(ValueError):
            report.get_summary("not-a-date", END)
        with self.assertRaises(ValueError):
            report.get_summary(END, START)


class TestProfitReport(TempDbTestCase):
    def test_profit_is_revenue_minus_cogs_minus_expenses(self):
        from report.finance_report import FinanceReport

        result = FinanceReport(db=self.db).get_profit_loss_report(START, END)
        self.assertAlmostEqual(result["revenue"], 1040.0)
        self.assertAlmostEqual(result["cogs"], 680.0)
        self.assertAlmostEqual(result["gross_profit"], 360.0)
        self.assertAlmostEqual(result["total_expenses"], 5800.0)
        self.assertAlmostEqual(result["net_profit"], -5440.0)
        self.assertAlmostEqual(result["profit"], -5440.0)  # legacy key
        self.assertAlmostEqual(result["profit_margin"], -5440.0 / 1040 * 100,
                               places=2)
        self.assertEqual(result["transactions"], 3)
        self.assertAlmostEqual(result["total_paid"], 770.0)
        self.assertAlmostEqual(result["total_due"], 270.0)

    def test_empty_range_profit_is_zero(self):
        from report.finance_report import FinanceReport

        result = FinanceReport(db=self.db).get_profit_loss_report(
            EMPTY_START, EMPTY_END)
        for key in ("revenue", "cogs", "gross_profit", "total_expenses",
                    "net_profit", "profit", "profit_margin"):
            self.assertEqual(result[key], 0.0, key)
        self.assertEqual(result["transactions"], 0)

    def test_today_profit_loss_uses_today_only(self):
        from report.finance_report import FinanceReport

        result = FinanceReport(db=self.db).get_today_profit_loss()
        self.assertAlmostEqual(result["revenue"], 300.0)
        self.assertAlmostEqual(result["cogs"], 200.0)
        self.assertAlmostEqual(result["net_profit"], 100.0)

    def test_monthly_expense_breakdown_uses_real_column(self):
        from report.finance_report import FinanceReport

        rows = FinanceReport(db=self.db).get_monthly_expense_breakdown(
            D2.year, D2.month)
        by_cat = {r["category"]: r["total"] for r in rows}
        self.assertAlmostEqual(by_cat.get("Rent", 0), 5000.0)
        self.assertAlmostEqual(by_cat.get("Utilities", 0), 800.0)

    def test_payment_method_breakdown(self):
        from report.finance_report import FinanceReport

        rows = FinanceReport(db=self.db).get_payment_method_breakdown(START, END)
        by_method = {r["payment_method"]: r for r in rows}
        self.assertAlmostEqual(by_method["cash"]["total"], 500.0)  # 400+100 paid
        self.assertEqual(by_method["cash"]["transactions"], 2)
        self.assertAlmostEqual(by_method["bkash"]["total"], 270.0)


class TestStockReport(TempDbTestCase):
    def test_summary_values_are_real(self):
        from report.stock_report import StockReport

        summary = StockReport(db=self.db).get_stock_summary()
        self.assertEqual(summary["total_products"], 3)
        self.assertEqual(summary["total_stock_units"], 13)
        self.assertAlmostEqual(summary["stock_value_sale"], 1900.0)
        self.assertAlmostEqual(summary["stock_value_cost"], 1200.0)
        self.assertAlmostEqual(summary["total_stock_value"], 1900.0)
        self.assertEqual(summary["out_of_stock"], 1)
        self.assertEqual(summary["low_stock"], 2)  # P2 (3<=5) and P3 (0<=5)

    def test_low_stock_uses_per_product_alert(self):
        from report.stock_report import StockReport

        names = {r["name"] for r in
                 StockReport(db=self.db).get_low_stock_items()}
        self.assertEqual(names, {"P2", "P3"})
        self.assertEqual(
            {r["name"] for r in StockReport(db=self.db).get_out_of_stock_items()},
            {"P3"})

    def test_stock_value_rows(self):
        from report.stock_report import StockReport

        rows = {r["name"]: r for r in
                StockReport(db=self.db).get_stock_value_report()}
        self.assertAlmostEqual(rows["P1"]["stock_value"], 1000.0)
        self.assertAlmostEqual(rows["P1"]["stock_cost_value"], 600.0)
        self.assertAlmostEqual(rows["P2"]["stock_value"], 900.0)


class TestDueExpenseServiceReports(TempDbTestCase):
    def test_due_report(self):
        from report.reports import ReportService

        report = ReportService(db=self.db).due_report(START, END)
        self.assertAlmostEqual(report["total_due"], 270.0)
        self.assertEqual(report["due_sale_count"], 2)
        self.assertEqual([r["invoice_no"] for r in report["rows"]],
                         ["INV-3", "INV-1"])
        per_customer = {r["customer_name"]: r["total_due"]
                        for r in report["per_customer"]}
        self.assertAlmostEqual(per_customer["C One"], 70.0)
        self.assertAlmostEqual(per_customer["C Two"], 200.0)

    def test_due_report_empty_range(self):
        from report.reports import ReportService

        report = ReportService(db=self.db).due_report(EMPTY_START, EMPTY_END)
        self.assertEqual(report["total_due"], 0.0)
        self.assertEqual(report["rows"], [])
        self.assertEqual(report["per_customer"], [])

    def test_expense_report_by_category(self):
        from report.reports import ReportService

        report = ReportService(db=self.db).expense_report(START, END)
        self.assertAlmostEqual(report["total_expenses"], 5800.0)
        self.assertEqual(report["expense_count"], 2)
        by_cat = {r["category"]: r["total"] for r in report["by_category"]}
        self.assertAlmostEqual(by_cat["Rent"], 5000.0)
        self.assertAlmostEqual(by_cat["Utilities"], 800.0)

    def test_service_report_counts_and_revenue(self):
        from report.reports import ReportService

        report = ReportService(db=self.db).service_report(START, END)
        summary = report["summary"]
        self.assertEqual(summary["total_services"], 4)
        self.assertEqual(summary["pending"], 1)
        self.assertEqual(summary["in_progress"], 1)
        self.assertEqual(summary["completed"], 1)
        self.assertEqual(summary["cancelled"], 1)
        self.assertAlmostEqual(summary["total_revenue"], 2000.0)
        self.assertEqual(len(report["rows"]), 4)

    def test_technician_performance_uses_roles_table(self):
        from report.service_report import ServiceReport

        rows = {r["full_name"]: r for r in
                ServiceReport(db=self.db).get_technician_performance(START, END)}
        self.assertIn("Admin", rows)
        self.assertEqual(rows["Admin"]["total_services"], 2)
        self.assertEqual(rows["Admin"]["completed"], 1)
        self.assertAlmostEqual(rows["Admin"]["avg_charges"], 850.0)
        self.assertAlmostEqual(rows["Admin"]["completed_revenue"], 1200.0)
        self.assertEqual(rows["Manager"]["total_services"], 1)
        self.assertEqual(rows["Manager"]["completed"], 0)


class TestChartSeriesAndAnalytics(TempDbTestCase):
    def test_chart_series_real_per_day_values(self):
        from report.reports import ReportService

        series = ReportService(db=self.db).chart_series(START, END)["series"]
        self.assertEqual(len(series), 3)
        by_date = {row["date"]: row for row in series}
        self.assertAlmostEqual(by_date[D2.isoformat()]["revenue"], 470.0)
        self.assertAlmostEqual(by_date[D2.isoformat()]["cogs"], 320.0)
        self.assertAlmostEqual(by_date[D2.isoformat()]["expenses"], 5000.0)
        self.assertAlmostEqual(by_date[D2.isoformat()]["net_profit"], -4850.0)
        self.assertAlmostEqual(by_date[D1.isoformat()]["net_profit"], -690.0)
        self.assertAlmostEqual(by_date[D0.isoformat()]["net_profit"], 100.0)
        self.assertEqual(by_date[D0.isoformat()]["sales_count"], 1)

    def test_chart_series_includes_zero_gap_days(self):
        from report.reports import ReportService

        wide = ReportService(db=self.db).chart_series(
            (D2 - timedelta(days=2)).isoformat(), END)["series"]
        self.assertEqual(len(wide), 5)
        gap = wide[0]
        self.assertEqual(gap["revenue"], 0.0)
        self.assertEqual(gap["net_profit"], 0.0)

    def test_analytics_daily_sales_and_top_products_are_real(self):
        from analytics.analytics_engine import SalesAnalytics

        analytics = SalesAnalytics()
        analytics.db = self.db
        daily = {row["date"]: row for row in analytics.get_daily_sales(30)}
        self.assertAlmostEqual(daily[D0.isoformat()]["total_revenue"], 300.0)
        self.assertAlmostEqual(daily[D1.isoformat()]["total_revenue"], 270.0)
        self.assertAlmostEqual(daily[D2.isoformat()]["total_revenue"], 470.0)
        self.assertNotIn(D_OLD.isoformat(), daily)
        top = analytics.get_top_products(10)
        self.assertEqual(top[0]["product_name"], "P2")  # revenue 600
        self.assertAlmostEqual(top[0]["total_revenue"], 600.0)
        self.assertEqual(top[0]["quantity_sold"], 2)

    def test_analytics_daily_profit_series(self):
        from analytics.analytics_engine import FinancialAnalytics

        analytics = FinancialAnalytics()
        analytics.db = self.db
        series = {row["date"]: row for row in
                  analytics.get_daily_profit(START, END)}
        self.assertAlmostEqual(series[D2.isoformat()]["net_profit"], -4850.0)
        self.assertAlmostEqual(series[D0.isoformat()]["net_profit"], 100.0)


class TestPermissions(TempDbTestCase):
    def test_cashier_cannot_view_any_report(self):
        from report.reports import ReportService

        service = ReportService(db=self.db, user_id=self.cashier_id)
        with self.assertRaises(PermissionError):
            service.sales_report(START, END)
        with self.assertRaises(PermissionError):
            service.profit_report(START, END)
        with self.assertRaises(PermissionError):
            service.stock_report()

    def test_viewer_can_view_sales_but_not_profit(self):
        from report.reports import ReportService

        service = ReportService(db=self.db, user_id=self.viewer_id)
        self.assertEqual(service.sales_report(START, END)["summary"]["total_sales"], 3)
        with self.assertRaises(PermissionError):
            service.profit_report(START, END)

    def test_manager_can_view_profit_and_export(self):
        from report.reports import ReportService

        service = ReportService(db=self.db, user_id=self.manager_id)
        self.assertAlmostEqual(
            service.profit_report(START, END)["net_profit"], -5440.0)
        result = service.export_report(
            "sales", START, END, "pdf", str(self.outdir / "mgr.pdf"))
        self.assertTrue(result["success"], result)

    def test_viewer_cannot_export(self):
        from report.reports import ReportService

        service = ReportService(db=self.db, user_id=self.viewer_id)
        with self.assertRaises(PermissionError):
            service.export_report("sales", START, END, "xlsx",
                                  str(self.outdir / "viewer.xlsx"))

    def test_no_user_means_trusted_caller(self):
        from report.reports import ReportService

        service = ReportService(db=self.db)
        self.assertEqual(service.sales_report(START, END)["summary"]["total_sales"], 3)


class TestPdfExport(TempDbTestCase):
    def _assert_real_pdf(self, path):
        data = Path(path).read_bytes()
        self.assertTrue(data.startswith(b"%PDF-"), data[:20])
        self.assertTrue(data.rstrip().endswith(b"%%EOF"))
        self.assertGreater(len(data), 500)
        # Cross-reference table must be present and well formed.
        self.assertIn(b"xref", data)
        self.assertIn(b"/Type /Page", data)
        if shutil.which("pdfinfo"):
            proc = subprocess.run(["pdfinfo", str(path)],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("Pages:", proc.stdout)
            return int([line for line in proc.stdout.splitlines()
                        if line.startswith("Pages:")][0].split(":")[1])
        return None

    def test_export_to_pdf_is_real_and_parseable(self):
        from report.pdf_export import export_to_pdf

        path = self.outdir / "sales.pdf"
        result = export_to_pdf(
            {"title": "Sales Report",
             "headers": ["Invoice", "Total"],
             "rows": [["INV-1", 470.0], ["INV-2", 270.0], ["INV-3", 300.0]]},
            str(path))
        self.assertTrue(result["success"], result)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["path"], str(path))
        self.assertTrue(Path(path).exists())
        self._assert_real_pdf(path)
        self.assertIn(b"Sales Report", Path(path).read_bytes())

    def test_export_empty_data_still_real_pdf(self):
        from report.pdf_export import export_to_pdf

        path = self.outdir / "empty.pdf"
        result = export_to_pdf([], str(path), title="Empty Report")
        self.assertTrue(result["success"], result)
        self._assert_real_pdf(path)

    def test_export_long_report_paginates(self):
        from report.pdf_export import export_to_pdf

        rows = [[f"INV-{i}", i * 10.0] for i in range(200)]
        path = self.outdir / "long.pdf"
        result = export_to_pdf({"title": "Long Report",
                                "headers": ["Invoice", "Total"], "rows": rows},
                               str(path))
        self.assertTrue(result["success"], result)
        self.assertGreater(result["pages"], 1)
        pages = self._assert_real_pdf(path)
        if pages is not None:
            self.assertEqual(pages, result["pages"])

    def test_report_service_pdf_export_matches_db(self):
        from report.reports import ReportService

        path = self.outdir / "service-sales.pdf"
        result = ReportService(db=self.db).export_report(
            "sales", START, END, "pdf", str(path))
        self.assertTrue(result["success"], result)
        self.assertGreater(result["pages"], 0)
        content = Path(path).read_bytes()
        self.assertIn(b"INV-1", content)
        self.assertIn(b"Total: 1040.00", content)  # summary total in the PDF
        self.assertIn(b"Sales: 3", content)

    def test_report_service_profit_pdf_export(self):
        from report.reports import ReportService

        path = self.outdir / "profit.pdf"
        result = ReportService(db=self.db).export_report(
            "profit", START, END, "pdf", str(path))
        self.assertTrue(result["success"], result)
        content = Path(path).read_bytes()
        self.assertIn(b"Net profit", content)
        self.assertIn(b"-5,440.00", content)
        self.assertIn(b"COGS uses each product", content)


class TestExcelExport(TempDbTestCase):
    def test_export_to_excel_is_real_xlsx(self):
        from report.excel_export import export_to_excel

        path = self.outdir / "sales.xlsx"
        result = export_to_excel(
            [{"Invoice": "INV-1", "Total": 470.0},
             {"Invoice": "INV-2", "Total": 270.0}],
            str(path))
        self.assertTrue(result["success"], result)
        self.assertEqual(result["status"], "ok")
        self.assertTrue(zipfile.is_zipfile(path))
        from openpyxl import load_workbook

        book = load_workbook(path)
        sheet = book["Report"]
        self.assertEqual([c.value for c in sheet[1]], ["Invoice", "Total"])
        self.assertEqual(sheet["A2"].value, "INV-1")
        self.assertAlmostEqual(sheet["B2"].value, 470.0)
        self.assertEqual(sheet.max_row, 3)

    def test_report_service_excel_export_matches_db(self):
        from report.reports import ReportService
        from openpyxl import load_workbook

        path = self.outdir / "profit.xlsx"
        result = ReportService(db=self.db).export_report(
            "profit", START, END, "xlsx", str(path))
        self.assertTrue(result["success"], result)
        self.assertTrue(zipfile.is_zipfile(path))
        book = load_workbook(path)
        details = book["Details"]
        values = {row[0].value: row[1].value for row in details.iter_rows(min_row=2)}
        self.assertAlmostEqual(values["Revenue"], 1040.0)
        self.assertAlmostEqual(values["Cost of goods sold (COGS)"], 680.0)
        self.assertAlmostEqual(values["Net profit"], -5440.0)
        self.assertEqual(values["Transactions"], 3)

    def test_export_empty_data_still_real_xlsx(self):
        from report.excel_export import export_to_excel
        from openpyxl import load_workbook

        path = self.outdir / "empty.xlsx"
        result = export_to_excel([], str(path))
        self.assertTrue(result["success"], result)
        self.assertTrue(zipfile.is_zipfile(path))
        book = load_workbook(path)
        self.assertEqual(book["Report"].max_row, 1)

    def test_export_bad_kind_and_format_rejected(self):
        from report.reports import ReportService

        service = ReportService(db=self.db)
        with self.assertRaises(ValueError):
            service.export_report("nope", START, END, "pdf",
                                  str(self.outdir / "x.pdf"))
        with self.assertRaises(ValueError):
            service.export_report("sales", START, END, "csv",
                                  str(self.outdir / "x.csv"))


if __name__ == "__main__":
    unittest.main()
