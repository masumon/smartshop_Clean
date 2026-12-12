"""Step 5 expenses / day-end / dashboard tests: expense CRUD with Decimal
amounts, category/date validation, permission gating and audit; day-end
closing totals recomputed from the live tables, double-close blocked,
reopen + re-close, counted-vs-expected cash difference; dashboard KPIs
from real DB data (empty shop = genuine zeros).

Run:  PYTHONPATH=$HOME/.local/lib/python3.12/site-packages \
      ENVIRONMENT=development python3 -m unittest test_step5_expenses_dayend -v

Uses only temporary databases, never the real shop DB: each test case
builds its own DatabaseManager and points the ``db.get_db()`` singleton
at it (so the auth audit path also lands in the temp DB), then restores
it in tearDown.
"""
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

os.environ.setdefault("ENVIRONMENT", "development")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

TODAY = date.today()
YESTERDAY = TODAY - timedelta(days=1)
TOMORROW = TODAY + timedelta(days=1)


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
        import db as dbmod
        self._prev_legacy = dbmod._legacy_db_instance
        dbmod._legacy_db_instance = self.db
        from auth.permissions import reset_permission_manager
        reset_permission_manager()

    def tearDown(self):
        from auth.permissions import reset_permission_manager
        import db as dbmod
        reset_permission_manager()
        dbmod._legacy_db_instance = self._prev_legacy
        self.db.close()
        self._tmp.cleanup()

    # -- fixtures ----------------------------------------------------------
    def seed_users(self):
        from auth.role import RoleManager
        from auth.user import UserManager

        RoleManager(self.db).ensure_default_roles()
        um = UserManager(self.db)
        ids = {}
        for username, role in (("admin1", "Admin"), ("mgr1", "Manager"),
                               ("cashier1", "Cashier"),
                               ("viewer1", "Viewer")):
            result = um.create_user(username, "TempPass#123",
                                    username.title(), role=role)
            self.assertTrue(result["success"], result)
            ids[role] = result["user_id"]
        return ids

    def managers(self):
        from auth.permissions import PermissionManager
        from expense_module.day_end import DayEndManager
        from expense_module.expense import ExpenseManager

        pm = PermissionManager(self.db)
        return (ExpenseManager(db=self.db, permission_manager=pm),
                DayEndManager(db=self.db, permission_manager=pm))

    def add_product(self, name, purchase, sale, stock=50, low=10):
        return self.db.execute(
            "INSERT INTO products (barcode, name, purchase_price, sale_price,"
            " stock_quantity, low_stock_alert, is_active)"
            " VALUES (?, ?, ?, ?, ?, ?, 1)",
            (f"BC-{name}", name, purchase, sale, stock, low))

    _invoice_seq = 0

    def add_sale(self, user_id, day, method, total, paid, due, items=(),
                 status="completed"):
        TempDbTestCase._invoice_seq += 1
        sale_id = self.db.execute(
            "INSERT INTO sales (invoice_no, user_id, total_amount, discount,"
            " tax, paid_amount, due_amount, payment_method, status,"
            " created_at) VALUES (?, ?, ?, 0, 0, ?, ?, ?, ?, ?)",
            (f"INV-T5-{TempDbTestCase._invoice_seq}", user_id, total,
             paid, due, method, status, f"{day.isoformat()} 12:00:00"))
        for product_id, qty, unit_price in items:
            self.db.execute(
                "INSERT INTO sale_items (sale_id, product_id, quantity,"
                " unit_price, total_price) VALUES (?, ?, ?, ?, ?)",
                (sale_id, product_id, qty, unit_price, qty * unit_price))
        return sale_id

    def audit_actions(self, user_id=None):
        rows = self.db.fetch_all("SELECT action, user_id FROM audit_log")
        if user_id is None:
            return [r["action"] for r in rows]
        return [r["action"] for r in rows if r["user_id"] == user_id]


class TestExpenseCrud(TempDbTestCase):
    def test_create_get_list_update_delete(self):
        users = self.seed_users()
        em, _ = self.managers()
        created = em.create_expense(
            "Rent", "100.10", "test rent", expense_date=TODAY.isoformat(),
            payment_method="cash", user_id=users["Manager"])
        self.assertTrue(created["success"], created)
        self.assertEqual(created["expense"]["amount"], Decimal("100.10"))
        self.assertEqual(created["expense"]["category"], "Rent")
        self.assertEqual(created["expense"]["user_id"], users["Manager"])
        self.assertTrue(created["expense_no"].startswith("EXP-"))
        expense_id = created["expense_id"]
        self.assertIn("expense_create",
                      self.audit_actions(users["Manager"]))

        # Same-second creates must still get unique numbers.
        numbers = {created["expense_no"]}
        for _ in range(5):
            result = em.create_expense(
                "Other", "1.00", "quick", expense_date=TODAY.isoformat(),
                user_id=users["Manager"])
            self.assertTrue(result["success"], result)
            numbers.add(result["expense_no"])
        self.assertEqual(len(numbers), 6)

        fetched = em.get_expense(expense_id)
        self.assertEqual(fetched["amount"], Decimal("100.10"))
        self.assertEqual(fetched["category_name"], "Rent")

        em.create_expense("Utilities", "50.00", "yesterday bill",
                          expense_date=YESTERDAY.isoformat(),
                          payment_method="card", user_id=users["Manager"])
        self.assertEqual(len(em.list_expenses(TODAY.isoformat(),
                                              TODAY.isoformat())), 6)
        self.assertEqual(len(em.list_expenses(YESTERDAY.isoformat(),
                                              YESTERDAY.isoformat())), 1)
        self.assertEqual(em.get_total_expenses(TODAY.isoformat(),
                                               TODAY.isoformat()),
                         Decimal("105.10"))
        # Monthly total must match the DB itself (robust even when
        # yesterday falls in the previous month, e.g. on the 1st).
        row = self.db.fetch_one(
            "SELECT COALESCE(SUM(amount), 0) AS t FROM expenses"
            " WHERE strftime('%Y-%m', expense_date) = ?",
            (TODAY.strftime("%Y-%m"),))
        self.assertEqual(
            em.get_monthly_expenses(TODAY.year, TODAY.month),
            Decimal(str(row["t"])).quantize(Decimal("0.01")))

        updated = em.update_expense(expense_id, user_id=users["Manager"],
                                    amount="150.55", category="Utilities")
        self.assertTrue(updated["success"], updated)
        self.assertEqual(updated["expense"]["amount"], Decimal("150.55"))
        self.assertEqual(updated["expense"]["category"], "Utilities")
        self.assertIn("expense_update",
                      self.audit_actions(users["Manager"]))

        deleted = em.delete_expense(expense_id, user_id=users["Admin"])
        self.assertTrue(deleted["success"], deleted)
        self.assertIsNone(em.get_expense(expense_id))
        self.assertIn("expense_delete", self.audit_actions(users["Admin"]))
        # Deleting twice is a clean not-found, not a crash.
        self.assertFalse(em.delete_expense(expense_id,
                                           user_id=users["Admin"])["success"])

    def test_create_rejects_bad_input(self):
        users = self.seed_users()
        em, _ = self.managers()
        manager = users["Manager"]
        bad = [
            dict(category="Rent", amount="0"),
            dict(category="Rent", amount="-5"),
            dict(category="Rent", amount="abc"),
            dict(category="Rent", amount=None),
            dict(category="NoSuchCategory", amount="10"),
            dict(category="Rent", amount="10",
                 expense_date="2026-13-01"),
            dict(category="Rent", amount="10",
                 expense_date=TOMORROW.isoformat()),
            dict(category="Rent", amount="10", description="  "),
            dict(category="Rent", amount="10", payment_method="barter"),
        ]
        for kwargs in bad:
            result = em.create_expense(user_id=manager, **kwargs)
            self.assertFalse(result["success"], kwargs)
            self.assertIn("message", result)
        self.assertEqual(em.get_all_expenses(), [])

    def test_totals_by_category(self):
        users = self.seed_users()
        em, _ = self.managers()
        em.create_expense("Rent", "100", "r1",
                          expense_date=TODAY.isoformat(),
                          user_id=users["Manager"])
        em.create_expense("Rent", "50", "r2",
                          expense_date=TODAY.isoformat(),
                          user_id=users["Manager"])
        em.create_expense("Salary", "1000", "s1",
                          expense_date=TODAY.isoformat(),
                          payment_method="bank_transfer",
                          user_id=users["Manager"])
        by_category = {row["category"]: row["total"]
                       for row in em.get_expenses_by_category(
                           TODAY.isoformat(), TODAY.isoformat())}
        self.assertEqual(by_category, {"Rent": Decimal("150.00"),
                                       "Salary": Decimal("1000.00")})

    def test_permission_gating(self):
        users = self.seed_users()
        em, _ = self.managers()
        # Cashier and Viewer may not create expenses at all.
        for role in ("Cashier", "Viewer"):
            result = em.create_expense("Rent", "10", "x",
                                       user_id=users[role])
            self.assertFalse(result["success"], role)
            self.assertEqual(result["error"], "forbidden")
        created = em.create_expense("Rent", "10", "x",
                                    user_id=users["Manager"])
        self.assertTrue(created["success"], created)
        expense_id = created["expense_id"]
        # Cashier may not update; Manager may.
        self.assertEqual(em.update_expense(
            expense_id, user_id=users["Cashier"],
            amount="20")["error"], "forbidden")
        self.assertTrue(em.update_expense(
            expense_id, user_id=users["Manager"],
            amount="20")["success"])
        # Delete is Admin-only in the Step 4 matrix.
        self.assertEqual(em.delete_expense(
            expense_id, user_id=users["Manager"])["error"], "forbidden")
        self.assertTrue(em.delete_expense(expense_id,
                                          user_id=users["Admin"])["success"])
        # New categories are also gated.
        self.assertEqual(em.create_category(
            "Fuel", user_id=users["Cashier"])["error"], "forbidden")
        category = em.create_category("Fuel", user_id=users["Manager"])
        self.assertTrue(category["success"], category)
        self.assertTrue(em.create_expense(
            "Fuel", "30", "petrol", user_id=users["Manager"])["success"])


class TestDayEnd(TempDbTestCase):
    def seed_shop_day(self):
        users = self.seed_users()
        p1 = self.add_product("Pen", 60, 100, stock=50, low=10)
        p2 = self.add_product("Notebook", 200, 350, stock=5, low=10)
        admin = users["Admin"]
        # Today: cash 1000, card 500 paid / 200 due, mobile 300.
        self.add_sale(admin, TODAY, "cash", 1000, 1000, 0,
                      items=[(p1, 10, 100)])
        self.add_sale(admin, TODAY, "card", 700, 500, 200,
                      items=[(p2, 2, 350)])
        self.add_sale(admin, TODAY, "mobile_banking", 300, 300, 0,
                      items=[(p1, 3, 100)])
        # Cancelled sale today: must not count anywhere.
        self.add_sale(admin, TODAY, "cash", 200, 0, 200,
                      items=[(p1, 2, 100)], status="cancelled")
        # Yesterday: one cash sale of 400.
        self.add_sale(admin, YESTERDAY, "cash", 400, 400, 0,
                      items=[(p1, 4, 100)])
        em, dem = self.managers()
        em.create_expense("Rent", "100", "rent today",
                          expense_date=TODAY.isoformat(),
                          payment_method="cash", user_id=users["Manager"])
        em.create_expense("Utilities", "50", "card bill",
                          expense_date=TODAY.isoformat(),
                          payment_method="card", user_id=users["Manager"])
        em.create_expense("Marketing", "25", "leaflets",
                          expense_date=TODAY.isoformat(),
                          payment_method="cash", user_id=users["Manager"])
        em.create_expense("Rent", "999", "yesterday card rent",
                          expense_date=YESTERDAY.isoformat(),
                          payment_method="card", user_id=users["Manager"])
        return users, dem

    def test_summary_matches_db(self):
        users, dem = self.seed_shop_day()
        from expense_module.day_end import compute_day_summary

        summary = compute_day_summary(self.db, TODAY.isoformat())
        # Hand-computed: sales 1000+700+300; COGS 600+400+180.
        self.assertEqual(summary["sales_count"], 3)
        self.assertEqual(summary["total_sales"], Decimal("2000.00"))
        self.assertEqual(summary["cash_sales"], Decimal("1000.00"))
        self.assertEqual(summary["card_sales"], Decimal("500.00"))
        self.assertEqual(summary["mobile_sales"], Decimal("300.00"))
        self.assertEqual(summary["other_sales"], Decimal("0.00"))
        self.assertEqual(summary["due_amount"], Decimal("200.00"))
        self.assertEqual(summary["total_expenses"], Decimal("175.00"))
        self.assertEqual(summary["cash_expenses"], Decimal("125.00"))
        self.assertEqual(summary["expected_cash"], Decimal("875.00"))
        self.assertEqual(summary["cost_of_goods_sold"], Decimal("1180.00"))
        self.assertEqual(summary["profit"], Decimal("645.00"))
        # Cross-check against independent raw SQL over the same tables.
        raw = self.db.fetch_one(
            "SELECT COALESCE(SUM(total_amount), 0) AS t,"
            " COALESCE(SUM(paid_amount), 0) AS p,"
            " COALESCE(SUM(due_amount), 0) AS d FROM sales"
            " WHERE date(created_at, 'localtime') = ?"
            " AND LOWER(status) NOT IN ('cancelled', 'void', 'refunded')",
            (TODAY.isoformat(),))
        self.assertEqual(summary["total_sales"],
                         Decimal(str(raw["t"])).quantize(Decimal("0.01")))
        self.assertEqual(summary["due_amount"],
                         Decimal(str(raw["d"])).quantize(Decimal("0.01")))
        raw_exp = self.db.fetch_one(
            "SELECT COALESCE(SUM(amount), 0) AS t FROM expenses"
            " WHERE expense_date = ?", (TODAY.isoformat(),))
        self.assertEqual(summary["total_expenses"],
                         Decimal(str(raw_exp["t"])).quantize(Decimal("0.01")))

    def test_close_double_close_blocked_and_difference(self):
        users, dem = self.seed_shop_day()
        manager, cashier = users["Manager"], users["Cashier"]
        recon = dem.get_cash_reconciliation(TODAY.isoformat())
        self.assertEqual(recon["status"], "open")
        self.assertEqual(recon["expected_cash"], Decimal("875.00"))
        self.assertIsNone(recon["counted_cash"])

        # Cashier may not close; negative counted cash is invalid.
        self.assertEqual(dem.close_day_end(
            TODAY.isoformat(), 875, cashier)["error"], "forbidden")
        self.assertFalse(dem.close_day_end(
            YESTERDAY.isoformat(), -5, manager)["success"])

        closed = dem.close_day_end(TODAY.isoformat(), "875",
                                   manager, notes="exact")
        self.assertTrue(closed["success"], closed)
        closing = closed["closing"]
        self.assertEqual(closing["status"], "closed")
        self.assertEqual(closing["counted_cash"], Decimal("875.00"))
        self.assertEqual(closing["difference"], Decimal("0.00"))
        self.assertEqual(closing["total_sales"], Decimal("2000.00"))
        self.assertEqual(closing["expected_cash"], Decimal("875.00"))
        self.assertEqual(closing["closed_by"], manager)
        self.assertIn("day_end_close", self.audit_actions(manager))

        # Second close for the same day is blocked until reopen.
        again = dem.close_day_end(TODAY.isoformat(), 875, manager)
        self.assertFalse(again["success"])
        self.assertEqual(again["error"], "already_closed")

        # Yesterday: counted 500 vs expected 400 (cash sale, no cash exp).
        yday = dem.close_day_end(YESTERDAY.isoformat(), 500, manager)
        self.assertTrue(yday["success"], yday)
        self.assertEqual(yday["closing"]["expected_cash"],
                         Decimal("400.00"))
        self.assertEqual(yday["closing"]["difference"], Decimal("100.00"))

    def test_reopen_then_reclose(self):
        users, dem = self.seed_shop_day()
        manager, cashier = users["Manager"], users["Cashier"]
        self.assertTrue(dem.close_day_end(
            TODAY.isoformat(), 900, manager)["success"])
        # Reopen is gated the same way as close.
        self.assertEqual(dem.reopen_day_end(
            TODAY.isoformat(), cashier)["error"], "forbidden")
        # Reopening a day that was never closed fails cleanly.
        self.assertFalse(dem.reopen_day_end(
            "2026-01-05", manager)["success"])
        reopened = dem.reopen_day_end(TODAY.isoformat(), manager,
                                      reason="counted wrong")
        self.assertTrue(reopened["success"], reopened)
        self.assertEqual(reopened["closing"]["status"], "reopened")
        self.assertIn("day_end_reopen", self.audit_actions(manager))
        # Already reopened: cannot reopen again.
        self.assertEqual(dem.reopen_day_end(
            TODAY.isoformat(), manager)["error"], "not_closed")
        # Re-close updates the SAME row with fresh totals + new count.
        reclosed = dem.close_day_end(TODAY.isoformat(), "800", manager)
        self.assertTrue(reclosed["success"], reclosed)
        self.assertEqual(reclosed["closing"]["status"], "closed")
        self.assertEqual(reclosed["closing"]["counted_cash"],
                         Decimal("800.00"))
        self.assertEqual(reclosed["closing"]["difference"],
                         Decimal("-75.00"))
        self.assertEqual(reclosed["closing"]["total_sales"],
                         Decimal("2000.00"))
        self.assertEqual(
            len(dem.list_closings(TODAY.isoformat(), TODAY.isoformat())), 1)

    def test_close_empty_day(self):
        users, dem = self.seed_shop_day()
        closed = dem.close_day_end("2026-01-05", 0, users["Manager"])
        self.assertTrue(closed["success"], closed)
        self.assertEqual(closed["closing"]["total_sales"], Decimal("0.00"))
        self.assertEqual(closed["closing"]["sales_count"], 0)
        self.assertEqual(closed["closing"]["difference"], Decimal("0.00"))


class TestDashboardKpis(TempDbTestCase):
    def test_kpis_from_real_db(self):
        users, dem = TestDayEnd.seed_shop_day(self)
        from expense_module.day_end import get_dashboard_kpis

        kpis = get_dashboard_kpis(self.db, TODAY.isoformat())
        self.assertEqual(kpis["today_sales"], Decimal("2000.00"))
        self.assertEqual(kpis["today_sales_count"], 3)
        self.assertEqual(kpis["today_profit"], Decimal("645.00"))
        self.assertEqual(kpis["today_expenses"], Decimal("175.00"))
        self.assertEqual(kpis["today_due"], Decimal("200.00"))
        self.assertEqual(kpis["due_total"], Decimal("200.00"))
        # Only the Notebook (stock 5 <= alert 10) is low.
        self.assertEqual(kpis["low_stock_count"], 1)
        # Yesterday: sales 400, COGS 240, expenses 999 -> 400-240-999.
        yday = get_dashboard_kpis(self.db, YESTERDAY.isoformat())
        self.assertEqual(yday["today_sales"], Decimal("400.00"))
        self.assertEqual(yday["today_profit"], Decimal("-839.00"))

    def test_empty_shop_is_zero_not_fake(self):
        from expense_module.day_end import get_dashboard_kpis

        kpis = get_dashboard_kpis(self.db, TODAY.isoformat())
        for key in ("today_sales", "today_profit", "today_expenses",
                    "today_due", "due_total"):
            self.assertEqual(kpis[key], Decimal("0.00"), key)
        self.assertEqual(kpis["today_sales_count"], 0)
        self.assertEqual(kpis["low_stock_count"], 0)


class TestDayEndSchema(TempDbTestCase):
    def test_table_and_version(self):
        from db import CURRENT_SCHEMA_VERSION

        self.assertGreaterEqual(self.db.get_schema_version(), 5)
        self.assertEqual(self.db.get_schema_version(),
                         CURRENT_SCHEMA_VERSION)
        tables = {r["name"] for r in self.db.fetch_all(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertIn("day_end_closings", tables)
        # init_database() is idempotent: running it again keeps the table
        # and the version.
        self.db.init_database()
        self.assertEqual(self.db.get_schema_version(),
                         CURRENT_SCHEMA_VERSION)
        tables = {r["name"] for r in self.db.fetch_all(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertIn("day_end_closings", tables)


if __name__ == "__main__":
    unittest.main()
