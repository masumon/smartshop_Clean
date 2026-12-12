"""Step 5 products/stock/customers tests: barcode uniqueness + whitespace
normalisation, atomic stock movements with audit, per-product low stock,
negative-stock block (code + DB trigger), customer groups actually stored
+ group CRUD, derived customer due from the sales ledger, and Step 4
permission gating (user_id=None keeps the legacy unattributed path).

Run: ENVIRONMENT=development python -m unittest test_step5_products_customers -v

Uses only temporary databases (same isolation pattern as
test_step3_db/test_step4_auth/test_step5_sales) and never touches the
real shop database.
"""
import os
import sqlite3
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


class Step5ProductsCustomersTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test.db"
        self.db = make_db(self.db_path)
        self._seed_roles_and_users()
        from product.product import ProductManager
        from product.stock import StockManager
        from customer.customer import CustomerManager
        from customer.customer_group import CustomerGroupManager
        self.products = ProductManager(db=self.db)
        self.stock = StockManager(db=self.db)
        self.customers = CustomerManager(db=self.db)
        self.groups = CustomerGroupManager(db=self.db)

    def tearDown(self):
        self.db.close()
        self._tmp.cleanup()

    # -- seeding -----------------------------------------------------------
    def _seed_roles_and_users(self):
        from auth.permissions import (
            DEFAULT_ROLE_PERMISSIONS, serialize_permissions)
        from utils import hash_password

        self.role_ids = {}
        for name in ("Admin", "Manager", "Cashier", "Inventory", "Viewer"):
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
                               ("cashier", "Cashier"),
                               ("inventory", "Inventory"),
                               ("viewer", "Viewer")):
            self.user_ids[username] = self.db.execute(
                "INSERT INTO users (username, password, full_name, role_id,"
                " is_active) VALUES (?, ?, ?, ?, 1)",
                (username, hash_password("Password!123"), username,
                 self.role_ids[role]))

    # -- helpers -----------------------------------------------------------
    def _add_product(self, name, price=100, qty=0, barcode=None, alert=10,
                     **kwargs):
        result = self.products.add_product(
            name, price, qty, barcode=barcode or "", min_stock=alert,
            **kwargs)
        self.assertTrue(result["success"], result)
        return result["product_id"]

    def _stock_of(self, product_id):
        return self.db.fetch_one(
            "SELECT stock_quantity FROM products WHERE id = ?",
            (product_id,))["stock_quantity"]

    def _movement_count(self, product_id=None):
        if product_id is None:
            return self.db.fetch_one(
                "SELECT COUNT(*) AS c FROM stock_movements")["c"]
        return self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM stock_movements WHERE product_id = ?",
            (product_id,))["c"]

    def _audit_count(self, action):
        return self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM audit_log WHERE action = ?",
            (action,))["c"]

    # -- barcode -----------------------------------------------------------
    def test_barcode_lookup_normalizes_whitespace(self):
        pid = self._add_product("চা", barcode="  ABC123  ")
        stored = self.db.fetch_one(
            "SELECT barcode FROM products WHERE id = ?", (pid,))["barcode"]
        self.assertEqual(stored, "ABC123")
        for lookup in ("ABC123", "  ABC123", "ABC123  ", "\tABC123\n"):
            found = self.products.get_product_by_barcode(lookup)
            self.assertIsNotNone(found, lookup)
            self.assertEqual(found["id"], pid)
        # Blank lookups never match a product.
        self.assertIsNone(self.products.get_product_by_barcode(""))
        self.assertIsNone(self.products.get_product_by_barcode("   "))
        self.assertIsNone(self.products.get_product_by_barcode(None))
        # Same barcode with different padding is still a duplicate.
        dup = self.products.add_product("কফি", 200, 1, barcode=" ABC123 ")
        self.assertFalse(dup["success"])
        self.assertIn("বারকোড", dup["message"])

    def test_two_no_barcode_products_store_null(self):
        first = self._add_product("পণ্য এক", barcode="")
        second = self._add_product("পণ্য দুই", barcode="   ")
        for pid in (first, second):
            row = self.db.fetch_one(
                "SELECT barcode FROM products WHERE id = ?", (pid,))
            self.assertIsNone(row["barcode"])

    # -- stock movements -----------------------------------------------------
    def test_stock_movement_atomic_with_audit(self):
        pid = self._add_product("চাল", qty=0)
        bought = self.stock.record_movement(
            pid, "purchase", 10, reason="প্রথম ক্রয়",
            reference="SUP-1", unit_cost=40,
            user_id=self.user_ids["inventory"])
        self.assertTrue(bought["success"], bought)
        self.assertEqual((bought["stock_before"], bought["stock_after"]),
                         (0, 10))
        self.assertEqual(self._stock_of(pid), 10)

        sold = self.stock.record_movement(
            pid, "sale", -4, reason="বিক্রয়", reference="INV-1",
            user_id=self.user_ids["inventory"])
        self.assertTrue(sold["success"], sold)
        self.assertEqual((sold["stock_before"], sold["stock_after"]),
                         (10, 6))
        self.assertEqual(self._stock_of(pid), 6)

        rows = self.stock.get_stock_history(pid)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["movement_type"], "sale")
        self.assertEqual(rows[0]["quantity"], -4)
        self.assertEqual(rows[0]["stock_before"], 10)
        self.assertEqual(rows[0]["stock_after"], 6)
        self.assertEqual(rows[1]["movement_type"], "purchase")
        self.assertEqual(rows[1]["supplier"], "")
        self.assertEqual(self._audit_count("stock_movement"), 2)

    def test_negative_stock_blocked_and_nothing_half_saved(self):
        pid = self._add_product("ডাল", qty=5)
        before_movements = self._movement_count(pid)
        before_audit = self._audit_count("stock_movement")

        failed = self.stock.record_movement(
            pid, "sale", -6, reason="বেশি বিক্রয়",
            user_id=self.user_ids["inventory"])
        self.assertFalse(failed["success"])
        self.assertEqual(self._stock_of(pid), 5)
        self.assertEqual(self._movement_count(pid), before_movements)
        self.assertEqual(self._audit_count("stock_movement"), before_audit)

        # Same through the ProductManager entry point.
        failed2 = self.products.update_stock(
            pid, -6, user_id=self.user_ids["inventory"])
        self.assertFalse(failed2["success"])
        self.assertEqual(self._stock_of(pid), 5)
        self.assertEqual(self._movement_count(pid), before_movements)

    def test_negative_stock_db_trigger_backstop(self):
        pid = self._add_product("তেল", qty=3)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(
                "UPDATE products SET stock_quantity = -1 WHERE id = ?",
                (pid,))
        self.assertEqual(self._stock_of(pid), 3)
        # A legal update still works after the refused one.
        ok = self.stock.record_movement(pid, "adjustment", -3)
        self.assertTrue(ok["success"], ok)
        self.assertEqual(self._stock_of(pid), 0)

    def test_movement_validation(self):
        pid = self._add_product("আটা", qty=2)
        self.assertFalse(self.stock.record_movement(
            pid, "teleport", 1)["success"])
        self.assertFalse(self.stock.record_movement(
            pid, "purchase", 0)["success"])
        self.assertFalse(self.stock.record_movement(
            99999, "purchase", 1)["success"])
        self.assertFalse(self.stock.record_movement(
            pid, "purchase", -1, unit_cost=-5)["success"])
        self.assertEqual(self._stock_of(pid), 2)

    def test_add_stock_legacy_entry(self):
        pid = self._add_product("চিনি", qty=0)
        result = self.stock.add_stock(pid, 5, 45, supplier="রহিম ট্রেডার্স",
                                      user_id=self.user_ids["inventory"])
        self.assertTrue(result["success"], result)
        self.assertEqual(self._stock_of(pid), 5)
        row = self.stock.get_stock_history(pid)[0]
        self.assertEqual(row["movement_type"], "purchase")
        self.assertEqual(row["supplier"], "রহিম ট্রেডার্স")
        self.assertEqual(row["unit_cost"], 45)
        self.assertFalse(self.stock.add_stock(pid, 0, 45)["success"])
        self.assertFalse(self.stock.add_stock(pid, -2, 45)["success"])
        self.assertEqual(self._stock_of(pid), 5)

    # -- low stock -----------------------------------------------------------
    def test_low_stock_uses_per_product_alert(self):
        low5 = self._add_product("কম-৫", qty=5, alert=5)
        ok6 = self._add_product("ঠিক-৬", qty=6, alert=5)
        low2 = self._add_product("কম-২", qty=3, alert=2)  # not low: 3 > 2
        low10 = self._add_product("কম-১০", qty=10, alert=10)
        names = {row["name"] for row in
                 self.products.get_low_stock_products()}
        self.assertEqual(names, {"কম-৫", "কম-১০"})
        stock_names = {row["name"] for row in
                       self.stock.get_low_stock_products()}
        self.assertEqual(stock_names, {"কম-৫", "কম-১০"})
        # Fixed-threshold form still works for old callers.
        fixed = {row["name"] for row in
                 self.products.get_low_stock_products(threshold=6)}
        self.assertEqual(fixed, {"কম-৫", "ঠিক-৬", "কম-২"})
        # Inactive products never appear.
        self.products.delete_product(low10)
        names = {row["name"] for row in
                 self.products.get_low_stock_products()}
        self.assertEqual(names, {"কম-৫"})

    # -- customer groups -----------------------------------------------------
    def test_customer_group_stored_on_create(self):
        vip = self.groups.get_group_by_name("VIP")
        self.assertIsNotNone(vip)  # seeded by db.py defaults
        result = self.customers.add_customer(
            "রহিম", "01700000001", customer_group="VIP")
        self.assertTrue(result["success"], result)
        row = self.db.fetch_one(
            "SELECT customer_group_id FROM customers WHERE id = ?",
            (result["customer_id"],))
        self.assertEqual(row["customer_group_id"], vip["id"])
        with_due = self.customers.get_customer_with_due(
            result["customer_id"])
        self.assertEqual(with_due["customer_group"], "VIP")
        self.assertEqual(with_due["due_amount"], 0.0)

        # A brand-new group name is created and stored, not dropped.
        result2 = self.customers.add_customer(
            "করিম", "01700000002", customer_group="Premium")
        self.assertTrue(result2["success"], result2)
        premium = self.groups.get_group_by_name("Premium")
        self.assertIsNotNone(premium)
        row2 = self.db.fetch_one(
            "SELECT customer_group_id FROM customers WHERE id = ?",
            (result2["customer_id"],))
        self.assertEqual(row2["customer_group_id"], premium["id"])

    def test_group_crud_validation_and_duplicates(self):
        self.assertFalse(
            self.groups.create_group("", 0)["success"])
        self.assertFalse(
            self.groups.create_group("X", 0)["success"])  # too short
        self.assertFalse(
            self.groups.create_group("নতুন", 150)["success"])
        self.assertFalse(
            self.groups.create_group("নতুন", -1)["success"])
        self.assertFalse(
            self.groups.create_group("নতুন", "abc")["success"])

        created = self.groups.create_group("পাইকারি", 12, "পাইকারি ক্রেতা")
        self.assertTrue(created["success"], created)
        gid = created["group_id"]
        # Duplicate, even with different case / padding, is refused.
        self.assertFalse(
            self.groups.create_group(" পাইকারি ", 5)["success"])
        self.assertFalse(
            self.groups.create_group("পাইকারি", 5)["success"])

        # Update: rename clash refused, valid discount change accepted.
        other = self.groups.create_group("খুচরা", 0)
        self.assertFalse(self.groups.update_group(
            other["group_id"], name="পাইকারি")["success"])
        updated = self.groups.update_group(gid, discount_percent=15)
        self.assertTrue(updated["success"], updated)
        self.assertEqual(
            self.groups.get_group_by_id(gid)["discount_percent"], 15)
        self.assertFalse(
            self.groups.update_group(99999, name="নেই")["success"])
        self.assertFalse(
            self.groups.update_group(gid, discount_percent=101)["success"])

        # Delete: unused group goes; in-use group is refused.
        self.assertTrue(
            self.groups.delete_group(other["group_id"])["success"])
        self.assertIsNone(
            self.groups.get_group_by_id(other["group_id"]))
        self.customers.add_customer("সেলিম", "01700000003",
                                    customer_group="পাইকারি")
        in_use = self.groups.delete_group(gid)
        self.assertFalse(in_use["success"])
        self.assertIn("কাস্টমার", in_use["message"])
        self.assertIsNotNone(self.groups.get_group_by_id(gid))

    def test_update_customer_group_mapping_and_no_phantom_columns(self):
        created = self.customers.add_customer("জামাল", "01700000004")
        cid = created["customer_id"]
        # Old code accepted 'credit_limit'/'notes' then crashed (no such
        # columns). Now unknown keys are ignored, not fatal.
        result = self.customers.update_customer(
            cid, customer_group="Wholesale", credit_limit=5000,
            notes="ignore me")
        self.assertTrue(result["success"], result)
        row = self.customers.get_customer_with_due(cid)
        self.assertEqual(row["customer_group"], "Wholesale")
        wholesale = self.groups.get_group_by_name("Wholesale")
        self.assertEqual(row["customer_group_id"], wholesale["id"])
        # Duplicate phone on update is a clean failure, not a crash.
        self.customers.add_customer("অন্য", "01700000005")
        dup = self.customers.update_customer(cid, phone="01700000005")
        self.assertFalse(dup["success"])
        self.assertIn("ফোন", dup["message"])

    # -- derived due ---------------------------------------------------------
    def test_derived_due_from_sales_ledger(self):
        created = self.customers.add_customer("বাকির কাস্টমার",
                                              "01700000006")
        cid = created["customer_id"]
        admin = self.user_ids["admin"]
        # Deliberately corrupt the stored cached total: due must ignore it.
        self.db.execute(
            "UPDATE customers SET total_purchase = 99999 WHERE id = ?",
            (cid,))
        sales = [
            ("INV-1001", 1000, 400, "completed"),    # due 600
            ("INV-1002", 500, 500, "completed"),     # due 0
            ("INV-1003", 2000, 0, "cancelled"),      # must NOT count
            ("INV-1004", 800, 800, "returned"),      # due 0
            ("INV-1005", 300, 100, "partially_returned"),  # due 200
        ]
        for invoice, total, paid, status in sales:
            self.db.execute(
                "INSERT INTO sales (invoice_no, customer_id, user_id,"
                " total_amount, paid_amount, due_amount, status)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (invoice, cid, admin, total, paid, total - paid, status))
        self.assertEqual(self.customers.get_customer_due(cid), 800.0)
        ledger = self.customers.get_customer_ledger(cid)
        self.assertEqual(len(ledger), 4)  # cancelled sale excluded
        by_invoice = {row["invoice_no"]: row for row in ledger}
        self.assertEqual(by_invoice["INV-1001"]["due"], 600.0)
        self.assertEqual(by_invoice["INV-1005"]["due"], 200.0)
        self.assertNotIn("INV-1003", by_invoice)
        # No sales at all -> 0.0, and unknown customer -> 0.0.
        other = self.customers.add_customer("নতুন", "01700000007")
        self.assertEqual(
            self.customers.get_customer_due(other["customer_id"]), 0.0)
        self.assertEqual(self.customers.get_customer_due(99999), 0.0)

    # -- permissions -----------------------------------------------------------
    def test_mutations_permission_gated(self):
        viewer = self.user_ids["viewer"]
        cashier = self.user_ids["cashier"]
        inventory = self.user_ids["inventory"]
        admin = self.user_ids["admin"]

        # Viewer (read-only) is refused everywhere.
        self.assertFalse(self.products.add_product(
            "নিষিদ্ধ", 100, 1, user_id=viewer)["success"])
        self.assertFalse(self.customers.add_customer(
            "নিষিদ্ধ", "01700000010", user_id=viewer)["success"])
        pid = self._add_product("অনুমতি পণ্য", qty=5)
        self.assertFalse(self.stock.record_movement(
            pid, "purchase", 1, user_id=viewer)["success"])
        self.assertFalse(self.groups.create_group(
            "নিষিদ্ধ", 0, user_id=viewer)["success"])
        self.assertEqual(self._stock_of(pid), 5)

        # Cashier may manage customers but not products/stock.
        self.assertTrue(self.customers.add_customer(
            "ক্যাশিয়ার কাস্টমার", "01700000011",
            user_id=cashier)["success"])
        self.assertFalse(self.products.add_product(
            "নিষিদ্ধ", 100, 1, user_id=cashier)["success"])
        self.assertFalse(self.stock.record_movement(
            pid, "purchase", 1, user_id=cashier)["success"])

        # Inventory may manage products/stock but not customers.
        self.assertTrue(self.products.add_product(
            "ইনভেন্টরি পণ্য", 100, 1, user_id=inventory)["success"])
        self.assertTrue(self.stock.record_movement(
            pid, "purchase", 2, user_id=inventory)["success"])
        self.assertFalse(self.customers.add_customer(
            "নিষিদ্ধ", "01700000012", user_id=inventory)["success"])

        # Admin may do everything.
        self.assertTrue(self.products.add_product(
            "অ্যাডমিন পণ্য", 100, 1, user_id=admin)["success"])
        self.assertTrue(self.customers.add_customer(
            "অ্যাডমিন কাস্টমার", "01700000013",
            user_id=admin)["success"])
        self.assertTrue(self.stock.record_movement(
            pid, "purchase", 1, user_id=admin)["success"])
        self.assertTrue(self.groups.create_group(
            "অ্যাডমিন গ্রুপ", 0, user_id=admin)["success"])

        # Unknown / inactive user fails closed.
        self.assertFalse(self.products.add_product(
            "নিষিদ্ধ", 100, 1, user_id=99999)["success"])

    def test_legacy_path_without_actor_still_works(self):
        # user_id=None: the old unattributed path keeps working.
        product = self.products.add_product("লেগ্যাসি পণ্য", 100, 1)
        self.assertTrue(product["success"], product)
        self.assertTrue(self.stock.record_movement(
            product["product_id"], "purchase", 3)["success"])
        self.assertTrue(self.customers.add_customer(
            "লেগ্যাসি", "01700000014")["success"])
        self.assertTrue(
            self.groups.create_group("লেগ্যাসি গ্রুপ", 0)["success"])


if __name__ == "__main__":
    unittest.main()
