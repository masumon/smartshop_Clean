"""Step 5 sales-core tests: atomic sales, DB-derived prices, stock guards,
unique invoices, returns/refunds, due + payments, permissions, audit.

Run: ENVIRONMENT=development python -m unittest test_step5_sales -v

Uses only temporary databases (same isolation pattern as
test_step3_db/test_step4_auth) and never touches the real shop database.
"""
import os
import threading
import unittest
from pathlib import Path
import sys
import tempfile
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


class FailingSync:
    """Every sync step raises: a committed sale must survive it."""

    def __getattr__(self, name):
        def _call(*args, **kwargs):
            raise RuntimeError("sync is down")
        return _call


class Step5TestCase(unittest.TestCase):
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

    # -- seeding -----------------------------------------------------------
    def _seed_roles_and_users(self):
        from auth.permissions import (
            DEFAULT_ROLE_PERMISSIONS, serialize_permissions)
        from utils import hash_password

        self.role_ids = {}
        for name in ("Admin", "Manager", "Cashier", "Viewer"):
            # 'Admin' already exists from the default seed; upsert the
            # Step 4 permission matrix for every role we use.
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
        # A separate inactive cashier for the inactive-user test.
        self.inactive_id = self.db.execute(
            "INSERT INTO users (username, password, full_name, role_id,"
            " is_active) VALUES (?, ?, ?, ?, 0)",
            ("ghost", hash_password("Password!123"), "ghost",
             self.role_ids["Cashier"]))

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

    def sale_count(self):
        return self.db.fetch_one("SELECT COUNT(*) AS c FROM sales")["c"]

    def audit_rows(self, action):
        return self.db.fetch_all(
            "SELECT * FROM audit_log WHERE action = ?", (action,))

    def sell(self, items=None, user="cashier", **kwargs):
        kwargs.setdefault("customer_id", self.customer)
        kwargs.setdefault("user_id", self.user_ids[user])
        kwargs.setdefault("paid_amount", 0)
        return self.mgr.create_sale(
            items=items if items is not None else
            [{"product_id": self.pen, "quantity": 2}],
            **kwargs)


class TestHappyPath(Step5TestCase):
    def test_db_prices_win_and_everything_lands(self):
        # Client tries to undercharge: ৳1/unit and a fake total.
        result = self.sell(
            [{"product_id": self.pen, "quantity": 2,
              "unit_price": 1, "total_price": 2},
             {"product_id": self.notebook, "quantity": 1,
              "unit_price": 1, "total_price": 1}],
            discount=50, paid_amount=200, payment_method="cash")
        self.assertTrue(result["success"], result)
        # DB prices: 2x100 + 1x250 = 450, minus 50 discount = 400.
        self.assertEqual(result["total_amount"], 400)
        self.assertEqual(result["paid_amount"], 200)
        self.assertEqual(result["due_amount"], 200)
        self.assertEqual(result["points_earned"], 4)  # 1 pt per ৳100

        sale = self.mgr.get_sale(result["sale_id"])
        self.assertEqual(len(sale["items"]), 2)
        pen_line = [i for i in sale["items"]
                    if i["product_id"] == self.pen][0]
        self.assertEqual(pen_line["unit_price"], 100)
        self.assertEqual(pen_line["total_price"], 200)

        self.assertEqual(self.stock(self.pen), 8)
        self.assertEqual(self.stock(self.notebook), 4)
        customer = self.db.fetch_one(
            "SELECT total_purchase, loyalty_points FROM customers"
            " WHERE id = ?", (self.customer,))
        self.assertEqual(customer["total_purchase"], 400)
        self.assertEqual(customer["loyalty_points"], 4)
        payments = self.mgr.get_sale_payments(result["sale_id"])
        self.assertEqual(len(payments), 1)
        self.assertEqual(payments[0]["amount"], 200)
        self.assertEqual(payments[0]["status"], "success")
        self.assertEqual(len(self.audit_rows("sale_create")), 1)
        self.assertTrue(self.sync.calls)  # post-commit sync was attempted

    def test_walk_in_sale_without_customer(self):
        result = self.mgr.create_sale(
            None, self.user_ids["cashier"],
            [{"product_id": self.pen, "quantity": 1}],
            paid_amount=100)
        self.assertTrue(result["success"], result)
        self.assertEqual(result["points_earned"], 0)
        self.assertEqual(self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM loyalty_transactions")["c"], 0)

    def test_full_due_sale_and_customer_due(self):
        result = self.sell(paid_amount=0, payment_method="due")
        self.assertTrue(result["success"], result)
        self.assertEqual(result["due_amount"], 200)
        self.assertEqual(self.mgr.get_customer_due(self.customer), 200)
        dues = self.mgr.get_customer_dues(self.customer)
        self.assertEqual(len(dues), 1)

    def test_line_discount_and_tax(self):
        result = self.sell(
            [{"product_id": self.pen, "quantity": 2, "discount": 20}],
            discount=10, tax=15, paid_amount=185)
        self.assertTrue(result["success"], result)
        # 200 - 20 line discount = 180; - 10 discount + 15 tax = 185.
        self.assertEqual(result["total_amount"], 185)
        self.assertEqual(result["due_amount"], 0)

    def test_duplicate_product_lines_merge(self):
        result = self.sell(
            [{"product_id": self.pen, "quantity": 1},
             {"product_id": self.pen, "quantity": 2}],
            paid_amount=300)
        self.assertTrue(result["success"], result)
        self.assertEqual(result["total_amount"], 300)
        self.assertEqual(self.stock(self.pen), 7)


class TestAtomicity(Step5TestCase):
    def test_mid_transaction_failure_rolls_everything_back(self):
        import sale.sale as sale_module

        before_stock = self.stock(self.pen)
        with mock.patch.object(
                sale_module, "record_audit",
                side_effect=RuntimeError("audit store exploded")):
            result = self.sell(paid_amount=200)
        self.assertFalse(result["success"])
        self.assertEqual(self.sale_count(), 0)
        self.assertEqual(self.stock(self.pen), before_stock)
        self.assertEqual(self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM payment_transactions")["c"], 0)
        self.assertEqual(self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM loyalty_transactions")["c"], 0)
        customer = self.db.fetch_one(
            "SELECT total_purchase, loyalty_points FROM customers"
            " WHERE id = ?", (self.customer,))
        self.assertEqual(customer["total_purchase"], 0)
        self.assertEqual(customer["loyalty_points"], 0)

    def test_second_line_out_of_stock_writes_nothing(self):
        result = self.sell(
            [{"product_id": self.pen, "quantity": 1},
             {"product_id": self.notebook, "quantity": 99}],
            paid_amount=100)
        self.assertFalse(result["success"])
        self.assertIn("স্টক", result["message"])
        self.assertEqual(self.sale_count(), 0)
        self.assertEqual(self.stock(self.pen), 10)
        self.assertEqual(self.stock(self.notebook), 5)

    def test_sync_failure_cannot_fail_a_committed_sale(self):
        from sale.sale import SaleManager
        mgr = SaleManager(db=self.db, sync=FailingSync())
        result = mgr.create_sale(
            self.customer, self.user_ids["cashier"],
            [{"product_id": self.pen, "quantity": 1}], paid_amount=100)
        self.assertTrue(result["success"], result)
        self.assertEqual(self.sale_count(), 1)
        self.assertEqual(self.stock(self.pen), 9)


class TestValidation(Step5TestCase):
    def test_insufficient_stock_rejected(self):
        result = self.sell(
            [{"product_id": self.notebook, "quantity": 6}], paid_amount=0)
        self.assertFalse(result["success"])
        self.assertEqual(self.sale_count(), 0)
        self.assertEqual(self.stock(self.notebook), 5)

    def test_tampered_totals_are_ignored_not_trusted(self):
        # Even a "total_price" of ৳0.01 in the cart cannot change the sale.
        result = self.sell(
            [{"product_id": self.pen, "quantity": 3,
              "unit_price": 0.01, "total_price": 0.03}],
            paid_amount=300)
        self.assertTrue(result["success"], result)
        self.assertEqual(result["total_amount"], 300)

    def test_discount_over_subtotal_rejected(self):
        result = self.sell(discount=201, paid_amount=0)
        self.assertFalse(result["success"])
        self.assertEqual(self.sale_count(), 0)

    def test_paid_over_total_rejected(self):
        result = self.sell(paid_amount=201)
        self.assertFalse(result["success"])
        self.assertEqual(self.sale_count(), 0)

    def test_empty_cart_and_bad_quantities_rejected(self):
        for bad_items in ([], [{"product_id": self.pen, "quantity": 0}],
                          [{"product_id": self.pen, "quantity": -1}],
                          [{"product_id": self.pen, "quantity": 1.5}],
                          [{"product_id": 99999, "quantity": 1}],
                          [{"quantity": 1}]):
            result = self.sell(items=bad_items, paid_amount=0)
            self.assertFalse(result["success"], bad_items)
        self.assertEqual(self.sale_count(), 0)

    def test_unknown_customer_and_bad_method_rejected(self):
        result = self.sell(customer_id=99999, paid_amount=0)
        self.assertFalse(result["success"])
        result = self.sell(payment_method="bitcoin", paid_amount=0)
        self.assertFalse(result["success"])
        self.assertEqual(self.sale_count(), 0)


class TestInvoices(Step5TestCase):
    def test_invoice_numbers_have_random_suffix(self):
        from utils import generate_invoice_no
        first, second = generate_invoice_no(), generate_invoice_no()
        self.assertNotEqual(first, second)
        self.assertTrue(first.startswith("INV-"))
        self.assertGreater(len(first), len("INV-") + 14)

    def test_same_invoice_number_never_collides(self):
        import sale.sale as sale_module

        original = sale_module.generate_invoice_no
        calls = {"n": 0}

        def fixed_then_real():
            calls["n"] += 1
            if calls["n"] <= 2:
                return "INV-20261211000000"
            return original()

        with mock.patch.object(sale_module, "generate_invoice_no",
                               side_effect=fixed_then_real):
            first = self.sell(paid_amount=200)
            second = self.sell(paid_amount=200)
        self.assertTrue(first["success"], first)
        self.assertTrue(second["success"], second)
        self.assertEqual(first["invoice_no"], "INV-20261211000000")
        self.assertNotEqual(first["invoice_no"], second["invoice_no"])
        self.assertEqual(self.sale_count(), 2)

    def test_duplicate_invoice_blocked_by_schema(self):
        import sqlite3

        first = self.sell(paid_amount=200)
        self.assertTrue(first["success"], first)
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db.get_cursor() as cursor:
                cursor.execute(
                    "INSERT INTO sales (invoice_no, user_id, total_amount)"
                    " VALUES (?, ?, 1)",
                    (first["invoice_no"], self.user_ids["cashier"]))

    def test_concurrent_sales_get_unique_invoices(self):
        from db import DatabaseManager
        from sale.sale import SaleManager

        # One product with plenty of stock; one manager+connection per
        # thread, all pointed at the same temp file.
        managers = [SaleManager(db=make_db(self.db_path), sync=DummySync())
                    for _ in range(5)]
        barrier = threading.Barrier(5)
        results = []

        def _sell(mgr):
            barrier.wait(timeout=10)
            results.append(mgr.create_sale(
                self.customer, self.user_ids["cashier"],
                [{"product_id": self.pen, "quantity": 1}],
                paid_amount=100))

        threads = [threading.Thread(target=_sell, args=(m,))
                   for m in managers]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        for m in managers:
            m.db.close()
        self.assertEqual(len(results), 5)
        self.assertTrue(all(r["success"] for r in results), results)
        invoices = [r["invoice_no"] for r in results]
        self.assertEqual(len(set(invoices)), 5)
        self.assertEqual(self.stock(self.pen), 5)


class TestReturns(Step5TestCase):
    def _paid_sale(self, qty=2, product=None, paid=None):
        product = product or self.pen
        price = 100 if product == self.pen else 250
        result = self.sell(
            [{"product_id": product, "quantity": qty}],
            paid_amount=price * qty if paid is None else paid)
        self.assertTrue(result["success"], result)
        return result

    def test_full_return_restores_everything(self):
        result = self._paid_sale(qty=2)
        returned = self.mgr.return_sale(
            result["sale_id"], self.user_ids["manager"],
            reason="damaged")
        self.assertTrue(returned["success"], returned)
        self.assertEqual(returned["refund_total"], 200)
        self.assertEqual(returned["refund_paid"], 200)
        self.assertEqual(returned["status"], "returned")
        self.assertEqual(self.stock(self.pen), 10)
        sale = self.mgr.get_sale(result["sale_id"])
        self.assertEqual(sale["total_amount"], 0)
        self.assertEqual(sale["paid_amount"], 0)
        self.assertEqual(sale["due_amount"], 0)
        customer = self.db.fetch_one(
            "SELECT total_purchase, loyalty_points FROM customers"
            " WHERE id = ?", (self.customer,))
        self.assertEqual(customer["total_purchase"], 0)
        self.assertEqual(customer["loyalty_points"], 0)
        payments = self.mgr.get_sale_payments(result["sale_id"])
        self.assertEqual(len(payments), 2)  # pay + refund
        self.assertEqual(payments[1]["amount"], -200)
        self.assertEqual(payments[1]["status"], "refunded")
        self.assertEqual(len(self.audit_rows("sale_return")), 1)

    def test_partial_return_then_rest(self):
        result = self._paid_sale(qty=3)
        first = self.mgr.return_sale(
            result["sale_id"], self.user_ids["manager"],
            items=[{"product_id": self.pen, "quantity": 1}])
        self.assertTrue(first["success"], first)
        self.assertEqual(first["refund_total"], 100)
        self.assertEqual(first["status"], "partially_returned")
        self.assertEqual(self.stock(self.pen), 8)
        sale = self.mgr.get_sale(result["sale_id"])
        self.assertEqual(sale["total_amount"], 200)
        self.assertEqual(sale["due_amount"], 0)
        second = self.mgr.return_sale(result["sale_id"],
                                      self.user_ids["manager"])
        self.assertTrue(second["success"], second)
        self.assertEqual(second["status"], "returned")
        self.assertEqual(self.stock(self.pen), 10)

    def test_return_more_than_sold_and_double_return_rejected(self):
        result = self._paid_sale(qty=2)
        over = self.mgr.return_sale(
            result["sale_id"], self.user_ids["manager"],
            items=[{"product_id": self.pen, "quantity": 3}])
        self.assertFalse(over["success"])
        self.assertEqual(self.stock(self.pen), 8)
        ok = self.mgr.return_sale(result["sale_id"],
                                  self.user_ids["manager"])
        self.assertTrue(ok["success"], ok)
        again = self.mgr.return_sale(result["sale_id"],
                                     self.user_ids["manager"])
        self.assertFalse(again["success"])
        self.assertEqual(self.stock(self.pen), 10)

    def test_return_of_due_sale_shrinks_due_not_cash(self):
        # ৳200 sale, ৳50 paid, ৳150 due. Return 1 pen (৳100):
        # refund ৳100, but only ৳50 cash was ever taken, so ৳50 cash
        # back and the due falls by the other ৳50.
        result = self._paid_sale(qty=2, paid=50)
        self.assertEqual(result["due_amount"], 150)
        returned = self.mgr.return_sale(
            result["sale_id"], self.user_ids["manager"],
            items=[{"product_id": self.pen, "quantity": 1}])
        self.assertTrue(returned["success"], returned)
        self.assertEqual(returned["refund_total"], 100)
        self.assertEqual(returned["refund_paid"], 50)
        self.assertEqual(returned["total_amount"], 100)
        self.assertEqual(returned["paid_amount"], 0)
        self.assertEqual(returned["due_amount"], 100)


class TestDueAndPayments(Step5TestCase):
    def test_due_then_payments_to_zero(self):
        result = self.sell(
            [{"product_id": self.notebook, "quantity": 4}],
            paid_amount=400)  # total 1000, due 600
        self.assertTrue(result["success"], result)
        self.assertEqual(result["due_amount"], 600)

        pay1 = self.mgr.record_payment(
            result["sale_id"], self.user_ids["cashier"], 250, "cash")
        self.assertTrue(pay1["success"], pay1)
        self.assertEqual(pay1["paid_amount"], 650)
        self.assertEqual(pay1["due_amount"], 350)

        over = self.mgr.record_payment(
            result["sale_id"], self.user_ids["cashier"], 351, "cash")
        self.assertFalse(over["success"])

        pay2 = self.mgr.record_payment(
            result["sale_id"], self.user_ids["cashier"], 350,
            "mobile_banking")
        self.assertTrue(pay2["success"], pay2)
        self.assertEqual(pay2["due_amount"], 0)
        self.assertEqual(self.mgr.get_customer_due(self.customer), 0)

        payments = self.mgr.get_sale_payments(result["sale_id"])
        self.assertEqual(len(payments), 3)  # initial + 2 top-ups
        self.assertEqual(
            [p["amount"] for p in payments], [400, 250, 350])
        self.assertEqual(len(self.audit_rows("sale_payment")), 2)

    def test_payment_validation(self):
        result = self.sell(paid_amount=0, payment_method="due")
        sale_id = result["sale_id"]
        for bad in (0, -50, "lots"):
            pay = self.mgr.record_payment(
                sale_id, self.user_ids["cashier"], bad, "cash")
            self.assertFalse(pay["success"], bad)
        missing = self.mgr.record_payment(
            99999, self.user_ids["cashier"], 10, "cash")
        self.assertFalse(missing["success"])
        self.assertEqual(self.mgr.get_customer_due(self.customer), 200)

    def test_payment_processor_delegates_safely(self):
        from sale.payment import PaymentProcessor

        result = self.sell(paid_amount=100)  # total 200, due 100
        processor = PaymentProcessor(sale_manager=self.mgr)
        no_user = processor.process_payment(result["sale_id"], 50, "cash")
        self.assertFalse(no_user["success"])  # user_id is mandatory
        over = processor.process_payment(
            result["sale_id"], 101, "cash",
            user_id=self.user_ids["cashier"])
        self.assertFalse(over["success"])
        ok = processor.process_payment(
            result["sale_id"], 100, "cash",
            user_id=self.user_ids["cashier"])
        self.assertTrue(ok["success"], ok)
        self.assertEqual(ok["due_amount"], 0)
        self.assertEqual(processor.get_payment_methods(),
                         ["cash", "card", "mobile_banking",
                          "bank_transfer", "cheque", "due"])


class TestPermissions(Step5TestCase):
    def test_viewer_cannot_sell_or_pay(self):
        result = self.sell(user="viewer", paid_amount=200)
        self.assertFalse(result["success"])
        self.assertEqual(self.sale_count(), 0)

    def test_cashier_can_sell_but_cannot_return(self):
        result = self.sell(paid_amount=200)
        self.assertTrue(result["success"], result)
        denied = self.mgr.return_sale(
            result["sale_id"], self.user_ids["cashier"])
        self.assertFalse(denied["success"])
        self.assertEqual(self.stock(self.pen), 8)

    def test_manager_can_return_and_viewer_cannot(self):
        result = self.sell(paid_amount=200)
        denied = self.mgr.return_sale(
            result["sale_id"], self.user_ids["viewer"])
        self.assertFalse(denied["success"])
        allowed = self.mgr.return_sale(
            result["sale_id"], self.user_ids["manager"])
        self.assertTrue(allowed["success"], allowed)

    def test_inactive_or_unknown_user_cannot_sell(self):
        ghost = self.mgr.create_sale(
            self.customer, self.inactive_id,
            [{"product_id": self.pen, "quantity": 1}], paid_amount=100)
        self.assertFalse(ghost["success"])
        stranger = self.mgr.create_sale(
            self.customer, 99999,
            [{"product_id": self.pen, "quantity": 1}], paid_amount=100)
        self.assertFalse(stranger["success"])
        self.assertEqual(self.sale_count(), 0)

    def test_viewer_cannot_record_payment(self):
        result = self.sell(paid_amount=0, payment_method="due")
        denied = self.mgr.record_payment(
            result["sale_id"], self.user_ids["viewer"], 50, "cash")
        self.assertFalse(denied["success"])
        self.assertEqual(self.mgr.get_customer_due(self.customer), 200)


class TestSchema(Step5TestCase):
    def test_returned_quantity_column_and_version(self):
        from db import CURRENT_SCHEMA_VERSION

        columns = self.db.fetch_all("PRAGMA table_info(sale_items)")
        names = {row["name"] for row in columns}
        self.assertIn("returned_quantity", names)
        self.assertEqual(self.db.get_schema_version(),
                         CURRENT_SCHEMA_VERSION)
        indexes = self.db.fetch_all(
            "SELECT name FROM sqlite_master WHERE type = 'index'")
        self.assertIn("idx_payment_transactions_sale_id",
                      {row["name"] for row in indexes})


if __name__ == "__main__":
    unittest.main()
