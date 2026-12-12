"""Step 5/6 gap fixes (Step 8 worker D): sale ledger lines + due sales.

* Every committed sale writes one ``stock_movements`` row per line
  (negative qty, type 'sale', stock_before/after) in the SAME
  transaction as the stock change; a return writes a positive
  'return' row. A failed sale writes no ledger rows.
* A due sale (partial payment, or zero payment with method 'due')
  completes and records the unpaid part as ``due_amount``; bad
  quantities/prices are still rejected.

Run: ENVIRONMENT=test python -m unittest test_step5_gapfixes -v

Uses only temporary databases, never the real shop DB.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("ENVIRONMENT", "development")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def make_db(path):
    from db import DatabaseManager

    with mock.patch.dict(os.environ):
        os.environ.pop("ADMIN_PASSWORD", None)
        return DatabaseManager(db_path=path)


class DummySync:
    """Records sync calls; never raises, never touches a network."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def _call(*args, **kwargs):
            self.calls.append((name, args))
        return _call


class Step5GapFixTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test.db"
        self.db = make_db(self.db_path)
        self._seed_roles_and_users()
        self._seed_catalog()
        from sale.sale import SaleManager
        self.sync = DummySync()
        self.mgr = SaleManager(db=self.db, sync=self.sync)

    def tearDown(self):
        self.db.close()
        self._tmp.cleanup()

    # -- seeding (same pattern as test_step5_sales) ------------------------
    def _seed_roles_and_users(self):
        from auth.permissions import (
            DEFAULT_ROLE_PERMISSIONS, serialize_permissions)
        from utils import hash_password

        self.role_ids = {}
        for name in ("Admin", "Manager", "Cashier", "Viewer"):
            self.db.execute(
                "INSERT INTO roles (name, description, permissions)"
                " VALUES (?, ?, ?)"
                " ON CONFLICT(name) DO UPDATE SET"
                " permissions = excluded.permissions",
                (name, name, serialize_permissions(
                    DEFAULT_ROLE_PERMISSIONS[name])))
            row = self.db.fetch_one(
                "SELECT id FROM roles WHERE name = ?", (name,))
            self.role_ids[name] = row["id"]
        self.user_ids = {}
        for username, role in (("admin", "Admin"), ("manager", "Manager"),
                               ("cashier", "Cashier"), ("viewer", "Viewer")):
            self.user_ids[username] = self.db.execute(
                "INSERT INTO users (username, password, full_name, role_id,"
                " is_active) VALUES (?, ?, ?, ?, 1)",
                (username, hash_password("Password!123"), username,
                 self.role_ids[role]))

    def _seed_catalog(self):
        self.pen = self.db.execute(
            "INSERT INTO products (name, sale_price, purchase_price,"
            " stock_quantity) VALUES ('Pen', 100, 60, 10)")
        self.notebook = self.db.execute(
            "INSERT INTO products (name, sale_price, purchase_price,"
            " stock_quantity) VALUES ('Notebook', 250, 150, 5)")
        self.customer = self.db.execute(
            "INSERT INTO customers (name, phone) VALUES ('Rahim', '01700000001')")

    # -- helpers -----------------------------------------------------------
    def stock(self, product_id):
        return self.db.fetch_one(
            "SELECT stock_quantity FROM products WHERE id = ?",
            (product_id,))["stock_quantity"]

    def movements(self, product_id=None, movement_type=None):
        sql = "SELECT * FROM stock_movements"
        clauses, params = [], []
        if product_id is not None:
            clauses.append("product_id = ?")
            params.append(product_id)
        if movement_type is not None:
            clauses.append("movement_type = ?")
            params.append(movement_type)
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY id"
        return self.db.fetch_all(sql, tuple(params))

    def make_sale(self, items=None, **kwargs):
        kwargs.setdefault("customer_id", self.customer)
        kwargs.setdefault("user_id", self.user_ids["cashier"])
        kwargs.setdefault("paid_amount", 450)
        return self.mgr.create_sale(
            items=items or [{"product_id": self.pen, "quantity": 2},
                            {"product_id": self.notebook, "quantity": 1}],
            **kwargs)

    # -- ledger lines ------------------------------------------------------
    def test_sale_writes_ledger_lines(self):
        result = self.make_sale()
        self.assertTrue(result["success"], result)
        self.assertEqual(self.stock(self.pen), 8)
        self.assertEqual(self.stock(self.notebook), 4)
        pen_moves = self.movements(self.pen, "sale")
        self.assertEqual(len(pen_moves), 1)
        self.assertEqual(pen_moves[0]["quantity"], -2)
        self.assertEqual(pen_moves[0]["stock_before"], 10)
        self.assertEqual(pen_moves[0]["stock_after"], 8)
        self.assertEqual(pen_moves[0]["reference"], result["invoice_no"])
        nb_moves = self.movements(self.notebook, "sale")
        self.assertEqual(len(nb_moves), 1)
        self.assertEqual(nb_moves[0]["quantity"], -1)
        self.assertEqual(nb_moves[0]["stock_before"], 5)
        self.assertEqual(nb_moves[0]["stock_after"], 4)

    def test_full_return_writes_positive_ledger_lines(self):
        result = self.make_sale()
        self.assertTrue(result["success"], result)
        returned = self.mgr.return_sale(
            result["sale_id"], self.user_ids["manager"])
        self.assertTrue(returned["success"], returned)
        self.assertEqual(self.stock(self.pen), 10)
        self.assertEqual(self.stock(self.notebook), 5)
        pen_returns = self.movements(self.pen, "return")
        self.assertEqual(len(pen_returns), 1)
        self.assertEqual(pen_returns[0]["quantity"], 2)
        self.assertEqual(pen_returns[0]["stock_before"], 8)
        self.assertEqual(pen_returns[0]["stock_after"], 10)
        nb_returns = self.movements(self.notebook, "return")
        self.assertEqual(len(nb_returns), 1)
        self.assertEqual(nb_returns[0]["quantity"], 1)
        self.assertEqual(nb_returns[0]["stock_before"], 4)
        self.assertEqual(nb_returns[0]["stock_after"], 5)

    def test_partial_return_writes_ledger_only_for_returned_qty(self):
        result = self.make_sale()
        self.assertTrue(result["success"], result)
        returned = self.mgr.return_sale(
            result["sale_id"], self.user_ids["manager"],
            items=[{"product_id": self.pen, "quantity": 1}])
        self.assertTrue(returned["success"], returned)
        self.assertEqual(returned["status"], "partially_returned")
        self.assertEqual(self.stock(self.pen), 9)
        self.assertEqual(self.stock(self.notebook), 4)
        pen_returns = self.movements(self.pen, "return")
        self.assertEqual(len(pen_returns), 1)
        self.assertEqual(pen_returns[0]["quantity"], 1)
        self.assertEqual(pen_returns[0]["stock_before"], 8)
        self.assertEqual(pen_returns[0]["stock_after"], 9)
        self.assertEqual(self.movements(self.notebook, "return"), [])

    def test_failed_sale_writes_no_ledger_rows(self):
        result = self.mgr.create_sale(
            customer_id=self.customer, user_id=self.user_ids["cashier"],
            items=[{"product_id": self.pen, "quantity": 999}],
            paid_amount=0)
        self.assertFalse(result["success"])
        self.assertEqual(self.movements(), [])
        self.assertEqual(self.stock(self.pen), 10)

    # -- due sales ---------------------------------------------------------
    def test_full_due_sale_completes_and_records_due(self):
        result = self.mgr.create_sale(
            customer_id=self.customer, user_id=self.user_ids["cashier"],
            items=[{"product_id": self.pen, "quantity": 2}],
            paid_amount=0, payment_method="due")
        self.assertTrue(result["success"], result)
        self.assertEqual(float(result["total_amount"]), 200.0)
        self.assertEqual(float(result["paid_amount"]), 0.0)
        self.assertEqual(float(result["due_amount"]), 200.0)
        sale = self.mgr.get_sale(result["sale_id"])
        self.assertEqual(float(sale["due_amount"]), 200.0)
        self.assertEqual(float(self.mgr.get_customer_due(self.customer)),
                         200.0)

    def test_partial_payment_due_sale_records_remaining_due(self):
        result = self.mgr.create_sale(
            customer_id=self.customer, user_id=self.user_ids["cashier"],
            items=[{"product_id": self.pen, "quantity": 2}],
            paid_amount=50, payment_method="due")
        self.assertTrue(result["success"], result)
        self.assertEqual(float(result["due_amount"]), 150.0)
        self.assertEqual(float(self.mgr.get_customer_due(self.customer)),
                         150.0)

    def test_partial_payment_cash_sale_records_due_too(self):
        # A cash sale that is only partly paid still completes; the rest
        # is due (the UI only blocks this for non-due methods).
        result = self.mgr.create_sale(
            customer_id=self.customer, user_id=self.user_ids["cashier"],
            items=[{"product_id": self.pen, "quantity": 2}],
            paid_amount=50, payment_method="cash")
        self.assertTrue(result["success"], result)
        self.assertEqual(float(result["due_amount"]), 150.0)

    def test_mobile_banking_method_accepted(self):
        # The POS 'মোবাইল' button maps to this value; it must not be
        # rejected as an invalid payment method.
        result = self.mgr.create_sale(
            customer_id=self.customer, user_id=self.user_ids["cashier"],
            items=[{"product_id": self.pen, "quantity": 1}],
            paid_amount=100, payment_method="mobile_banking")
        self.assertTrue(result["success"], result)

    # -- validation still holds --------------------------------------------
    def test_bad_quantity_still_rejected(self):
        result = self.mgr.create_sale(
            customer_id=self.customer, user_id=self.user_ids["cashier"],
            items=[{"product_id": self.pen, "quantity": 0}],
            paid_amount=0, payment_method="due")
        self.assertFalse(result["success"])
        self.assertEqual(self.movements(), [])

    def test_overpayment_still_rejected(self):
        result = self.mgr.create_sale(
            customer_id=self.customer, user_id=self.user_ids["cashier"],
            items=[{"product_id": self.pen, "quantity": 1}],
            paid_amount=9999, payment_method="due")
        self.assertFalse(result["success"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
