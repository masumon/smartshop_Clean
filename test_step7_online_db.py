"""Step 7 online DB tests: POS's own separate online database schema.

Covers online_api/online_db.py + online_api/migrations/v5_online.sql:
schema creates twice idempotently, FKs enforced, idempotency UNIQUE
constraints reject duplicates, recompute_dashboard_summary matches
hand-computed totals, seed_api_user password verifies with bcrypt and
wrong passwords fail. Uses only temporary databases — never the real
database/smartshop.db.

Run: ENVIRONMENT=test /tmp/ss_venv/bin/python -m unittest test_step7_online_db -v
"""
import os
import sqlite3
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

os.environ.setdefault("ENVIRONMENT", "test")
ROOT = Path(__file__).resolve().parent
import sys

sys.path.insert(0, str(ROOT))

from online_api import online_db  # noqa: E402
from core.money import quantize_bdt, to_decimal  # noqa: E402

EXPECTED_TABLES = {
    "api_users", "products", "customers", "sales", "sale_items",
    "stock_movements", "payments", "sync_state", "dashboard_summary",
}


class TempOnlineDbTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "online_test.db"
        self.conn = online_db.init_online_db(self.db_path)

    def tearDown(self):
        self.conn.close()
        self._tmp.cleanup()

    # -- helpers ---------------------------------------------------------
    def tables(self):
        rows = self.conn.execute(
            "SELECT name FROM sqlite_master"
            " WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        return {row["name"] for row in rows}

    def add_product(self, name="Soap", purchase="50.00", sale="80.00",
                    stock=5, low_alert=10, barcode=None):
        cur = self.conn.execute(
            "INSERT INTO products (name, purchase_price, sale_price,"
            " stock_quantity, low_stock_alert, barcode)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (name, purchase, sale, stock, low_alert, barcode),
        )
        self.conn.commit()
        return cur.lastrowid

    def add_customer(self, name="Rahim", phone="01700000001"):
        cur = self.conn.execute(
            "INSERT INTO customers (name, phone) VALUES (?, ?)",
            (name, phone),
        )
        self.conn.commit()
        return cur.lastrowid

    def add_sale(self, invoice, customer_id=None, total="160.00",
                 discount="0.00", tax="0.00", paid="160.00", due="0.00",
                 status="completed", key=None, created_at="2026-12-11 10:00:00"):
        cur = self.conn.execute(
            "INSERT INTO sales (invoice_no, customer_id, total_amount,"
            " discount, tax, paid_amount, due_amount, status,"
            " idempotency_key, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (invoice, customer_id, total, discount, tax, paid, due,
             status, key, created_at),
        )
        self.conn.commit()
        return cur.lastrowid

    def add_sale_item(self, sale_id, product_id, qty=2, unit="80.00",
                      total="160.00", discount="0.00"):
        cur = self.conn.execute(
            "INSERT INTO sale_items (sale_id, product_id, quantity,"
            " unit_price, total_price, discount)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (sale_id, product_id, qty, unit, total, discount),
        )
        self.conn.commit()
        return cur.lastrowid


class TestInitIdempotent(TempOnlineDbTestCase):
    def test_schema_creates_all_tables(self):
        self.assertEqual(self.tables(), EXPECTED_TABLES)

    def test_schema_creates_twice_idempotently(self):
        # Second init on the same file must succeed and change nothing.
        conn2 = online_db.init_online_db(self.db_path)
        try:
            rows = conn2.execute(
                "SELECT name FROM sqlite_master"
                " WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
            self.assertEqual({r["name"] for r in rows}, EXPECTED_TABLES)
        finally:
            conn2.close()
        # And the original connection still works afterwards.
        self.assertEqual(self.tables(), EXPECTED_TABLES)

    def test_get_conn_pragmas(self):
        row = self.conn.execute("PRAGMA journal_mode").fetchone()
        self.assertEqual(str(row[0]).lower(), "wal")
        row = self.conn.execute("PRAGMA foreign_keys").fetchone()
        self.assertEqual(row[0], 1)
        self.assertIsInstance(self.conn.execute(
            "SELECT 1 AS one").fetchone()["one"], int)  # Row factory

    def test_indexes_exist_on_fk_and_sync_columns(self):
        rows = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index'"
            " AND name LIKE 'idx_%'"
        ).fetchall()
        names = {r["name"] for r in rows}
        for expected in (
            "idx_sales_customer_id", "idx_sale_items_sale_id",
            "idx_sale_items_product_id", "idx_stock_movements_product_id",
            "idx_payments_sale_id",
            "idx_sales_updated_at", "idx_products_updated_at",
            "idx_customers_updated_at", "idx_payments_updated_at",
            "idx_stock_movements_updated_at",
            "idx_sales_idempotency_key", "idx_payments_idempotency_key",
            "idx_stock_movements_idempotency_key",
            "idx_sync_state_status",
        ):
            self.assertIn(expected, names, f"missing index {expected}")


class TestForeignKeys(TempOnlineDbTestCase):
    def test_sale_with_unknown_customer_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO sales (invoice_no, customer_id, total_amount)"
                " VALUES ('INV-1', 9999, 100.00)"
            )

    def test_sale_item_with_unknown_sale_rejected(self):
        product_id = self.add_product()
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO sale_items (sale_id, product_id, quantity,"
                " unit_price, total_price) VALUES (9999, ?, 1, 80.00, 80.00)",
                (product_id,),
            )

    def test_sale_item_with_unknown_product_rejected(self):
        sale_id = self.add_sale("INV-1")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO sale_items (sale_id, product_id, quantity,"
                " unit_price, total_price) VALUES (?, 9999, 1, 80.00, 80.00)",
                (sale_id,),
            )

    def test_payment_with_unknown_sale_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO payments (sale_id, amount) VALUES (9999, 50.00)"
            )

    def test_stock_movement_with_unknown_product_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO stock_movements (product_id, movement_type,"
                " quantity, stock_before, stock_after)"
                " VALUES (9999, 'sale', -1, 5, 4)"
            )

    def test_delete_sale_cascades_to_items(self):
        product_id = self.add_product()
        sale_id = self.add_sale("INV-1")
        self.add_sale_item(sale_id, product_id)
        self.conn.execute("DELETE FROM sales WHERE id = ?", (sale_id,))
        self.conn.commit()
        count = self.conn.execute(
            "SELECT COUNT(*) AS n FROM sale_items").fetchone()["n"]
        self.assertEqual(count, 0)


class TestIdempotencyKeys(TempOnlineDbTestCase):
    def test_duplicate_sale_idempotency_key_rejected(self):
        self.add_sale("INV-1", key="sale:local-1")
        with self.assertRaises(sqlite3.IntegrityError):
            self.add_sale("INV-2", key="sale:local-1")

    def test_duplicate_payment_idempotency_key_rejected(self):
        sale_id = self.add_sale("INV-1")
        self.conn.execute(
            "INSERT INTO payments (sale_id, amount, idempotency_key)"
            " VALUES (?, 100.00, 'pay:local-1')", (sale_id,))
        self.conn.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO payments (sale_id, amount, idempotency_key)"
                " VALUES (?, 100.00, 'pay:local-1')", (sale_id,))

    def test_duplicate_stock_movement_idempotency_key_rejected(self):
        product_id = self.add_product()
        self.conn.execute(
            "INSERT INTO stock_movements (product_id, movement_type,"
            " quantity, stock_before, stock_after, idempotency_key)"
            " VALUES (?, 'sale', -1, 5, 4, 'move:local-1')", (product_id,))
        self.conn.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO stock_movements (product_id, movement_type,"
                " quantity, stock_before, stock_after, idempotency_key)"
                " VALUES (?, 'sale', -1, 5, 4, 'move:local-1')",
                (product_id,))

    def test_null_idempotency_key_allowed_multiple_times(self):
        # Sync always sets a key; legacy rows without one must not collide.
        self.add_sale("INV-1", key=None)
        self.add_sale("INV-2", key=None)


class TestMoneyColumns(TempOnlineDbTestCase):
    def test_numeric_money_stores_exact_two_decimals(self):
        product_id = self.add_product(purchase="50.10", sale="80.25")
        row = self.conn.execute(
            "SELECT purchase_price, sale_price FROM products WHERE id = ?",
            (product_id,)).fetchone()
        self.assertEqual(Decimal(str(row["purchase_price"])), Decimal("50.10"))
        self.assertEqual(Decimal(str(row["sale_price"])), Decimal("80.25"))

    def test_decimal_fraction_sums_exactly(self):
        # SQLite stores NUMERIC fractions as REAL, so a raw SQL SUM is a
        # binary float (0.30000000000000004). The module's contract is
        # that money is quantized at the boundary via core.money, so the
        # value the application ever sees must be exactly 0.30.
        self.add_sale("INV-1", total="0.10")
        self.add_sale("INV-2", total="0.20")
        row = self.conn.execute(
            "SELECT SUM(total_amount) AS s FROM sales").fetchone()
        self.assertEqual(quantize_bdt(to_decimal(row["s"])), Decimal("0.30"))


class TestUpdatedAtTriggers(TempOnlineDbTestCase):
    def test_product_updated_at_moves_on_update(self):
        product_id = self.add_product()
        self.conn.execute(
            "UPDATE products SET updated_at = '2000-01-01 00:00:00'"
            " WHERE id = ?", (product_id,))
        self.conn.commit()
        self.conn.execute(
            "UPDATE products SET stock_quantity = 4 WHERE id = ?",
            (product_id,))
        self.conn.commit()
        row = self.conn.execute(
            "SELECT updated_at FROM products WHERE id = ?",
            (product_id,)).fetchone()
        self.assertNotEqual(row["updated_at"], "2000-01-01 00:00:00")

    def test_triggers_rely_on_recursive_triggers_off(self):
        # The AFTER UPDATE triggers stamp updated_at with a second UPDATE,
        # which is safe only with SQLite's default recursive_triggers=OFF
        # (a re-fired trigger would recurse: CURRENT_TIMESTAMP has
        # 1-second resolution, so the WHEN guard cannot stop it within
        # the same second). Assert the precondition holds on every
        # connection this module opens — get_conn never enables it.
        row = self.conn.execute("PRAGMA recursive_triggers").fetchone()
        self.assertEqual(row[0], 0)
        product_id = self.add_product()
        self.conn.execute(
            "UPDATE products SET stock_quantity = 3 WHERE id = ?",
            (product_id,))
        self.conn.commit()
        row = self.conn.execute(
            "SELECT stock_quantity FROM products WHERE id = ?",
            (product_id,)).fetchone()
        self.assertEqual(row["stock_quantity"], 3)


class TestSeedApiUser(TempOnlineDbTestCase):
    def test_seed_and_verify_password(self):
        user_id = online_db.seed_api_user(
            self.db_path, "owner1", "S3cret-pass", "owner")
        self.assertIsInstance(user_id, int)
        conn = online_db.get_conn(self.db_path)
        try:
            self.assertTrue(
                online_db.verify_api_user(conn, "owner1", "S3cret-pass"))
        finally:
            conn.close()

    def test_wrong_password_fails(self):
        online_db.seed_api_user(self.db_path, "owner1", "S3cret-pass", "owner")
        conn = online_db.get_conn(self.db_path)
        try:
            self.assertFalse(
                online_db.verify_api_user(conn, "owner1", "wrong-pass"))
            self.assertFalse(
                online_db.verify_api_user(conn, "nobody", "S3cret-pass"))
        finally:
            conn.close()

    def test_password_stored_as_bcrypt_hash_not_plaintext(self):
        online_db.seed_api_user(self.db_path, "owner1", "S3cret-pass", "owner")
        row = self.conn.execute(
            "SELECT password_hash FROM api_users WHERE username = 'owner1'"
        ).fetchone()
        self.assertNotEqual(row["password_hash"], "S3cret-pass")
        self.assertTrue(row["password_hash"].startswith("$2b$"))

    def test_reseed_updates_password_and_role(self):
        online_db.seed_api_user(self.db_path, "admin1", "old-pass", "admin")
        online_db.seed_api_user(self.db_path, "admin1", "new-pass", "manager")
        conn = online_db.get_conn(self.db_path)
        try:
            self.assertFalse(
                online_db.verify_api_user(conn, "admin1", "old-pass"))
            self.assertTrue(
                online_db.verify_api_user(conn, "admin1", "new-pass"))
            row = conn.execute(
                "SELECT role FROM api_users WHERE username = 'admin1'"
            ).fetchone()
            self.assertEqual(row["role"], "manager")
        finally:
            conn.close()

    def test_invalid_role_rejected(self):
        with self.assertRaises(ValueError):
            online_db.seed_api_user(
                self.db_path, "bad1", "some-pass", "superuser")

    def test_empty_password_rejected(self):
        with self.assertRaises(ValueError):
            online_db.seed_api_user(self.db_path, "bad1", "", "viewer")


class TestRecomputeDashboardSummary(TempOnlineDbTestCase):
    def _seed_day(self):
        """Two completed sales on 2026-12-11, one cancelled, one on
        2026-12-10; hand-computed expected totals below."""
        soap = self.add_product(
            name="Soap", purchase="50.00", sale="80.00",
            stock=5, low_alert=10)
        rice = self.add_product(
            name="Rice", purchase="100.00", sale="150.00",
            stock=50, low_alert=10)
        oil = self.add_product(
            name="Oil", purchase="200.00", sale="300.00",
            stock=2, low_alert=5)
        cust = self.add_customer()
        # Sale 1 (2026-12-11): 2x soap @80 = 160, paid 100, due 60.
        s1 = self.add_sale("INV-1", cust, total="160.00", paid="100.00",
                           due="60.00", created_at="2026-12-11 10:00:00")
        self.add_sale_item(s1, soap, qty=2, unit="80.00", total="160.00")
        # Sale 2 (2026-12-11): 1x rice @150, paid in full.
        s2 = self.add_sale("INV-2", cust, total="150.00", paid="150.00",
                           due="0.00", created_at="2026-12-11 11:00:00")
        self.add_sale_item(s2, rice, qty=1, unit="150.00", total="150.00")
        # Cancelled sale same day: must NOT count.
        self.add_sale("INV-3", cust, total="999.00", paid="0.00",
                      due="999.00", status="cancelled",
                      created_at="2026-12-11 12:00:00")
        # Sale on the previous day: must NOT count in the 11th's totals.
        s4 = self.add_sale("INV-4", cust, total="300.00", paid="300.00",
                           due="0.00", created_at="2026-12-10 09:00:00")
        self.add_sale_item(s4, oil, qty=1, unit="300.00", total="300.00")
        return soap, rice, oil

    def test_recompute_matches_hand_computed_totals(self):
        self._seed_day()
        summary = online_db.recompute_dashboard_summary(
            self.conn, "2026-12-11")
        # total_sales: 160 + 150 = 310 (cancelled 999 and 10th's 300 out).
        self.assertEqual(summary["total_sales"], Decimal("310.00"))
        self.assertEqual(summary["total_orders"], 2)
        # total_profit: soap (80-50)*2 = 60; rice (150-100)*1 = 50 -> 110.
        self.assertEqual(summary["total_profit"], Decimal("110.00"))
        # low stock: soap 5<=10 yes, oil 2<=5 yes, rice 50<=10 no -> 2.
        self.assertEqual(summary["low_stock_count"], 2)
        # due_total is cumulative over COMPLETED sales only: 60 (INV-1).
        # The cancelled INV-3 due of 999 is never owed.
        self.assertEqual(summary["due_total"], Decimal("60.00"))

    def test_recompute_is_idempotent_and_refreshes(self):
        self._seed_day()
        first = online_db.recompute_dashboard_summary(self.conn, "2026-12-11")
        second = online_db.recompute_dashboard_summary(self.conn, "2026-12-11")
        self.assertEqual(first, second)
        rows = self.conn.execute(
            "SELECT COUNT(*) AS n FROM dashboard_summary"
            " WHERE date = '2026-12-11'").fetchone()["n"]
        self.assertEqual(rows, 1)
        # A new sale changes the stored row on the next recompute.
        cust = self.conn.execute(
            "SELECT id FROM customers LIMIT 1").fetchone()["id"]
        self.add_sale("INV-5", cust, total="40.00", paid="40.00",
                      due="0.00", created_at="2026-12-11 15:00:00")
        third = online_db.recompute_dashboard_summary(self.conn, "2026-12-11")
        self.assertEqual(third["total_sales"], Decimal("350.00"))
        self.assertEqual(third["total_orders"], 3)

    def test_recompute_empty_day_is_zeros(self):
        summary = online_db.recompute_dashboard_summary(self.conn, "2026-12-11")
        self.assertEqual(summary["total_sales"], Decimal("0.00"))
        self.assertEqual(summary["total_orders"], 0)
        self.assertEqual(summary["total_profit"], Decimal("0.00"))
        self.assertEqual(summary["low_stock_count"], 0)
        self.assertEqual(summary["due_total"], Decimal("0.00"))
        stored = online_db.get_dashboard_summary(self.conn, "2026-12-11")
        self.assertEqual(stored["total_sales"], Decimal("0.00"))

    def test_get_dashboard_summary_none_when_never_computed(self):
        self.assertIsNone(
            online_db.get_dashboard_summary(self.conn, "2026-12-11"))

    def test_recompute_rejects_bad_date(self):
        with self.assertRaises(ValueError):
            online_db.recompute_dashboard_summary(self.conn, "11-12-2026")
        with self.assertRaises(ValueError):
            online_db.recompute_dashboard_summary(self.conn, "2026-13-40")


class TestSyncState(TempOnlineDbTestCase):
    def test_sync_state_primary_key_and_status_check(self):
        self.conn.execute(
            "INSERT INTO sync_state (entity_type, entity_id, status)"
            " VALUES ('sale', 1, 'synced')")
        self.conn.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO sync_state (entity_type, entity_id, status)"
                " VALUES ('sale', 1, 'synced')")
        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                "INSERT INTO sync_state (entity_type, entity_id, status)"
                " VALUES ('sale', 2, 'unknown-status')")


if __name__ == "__main__":
    unittest.main()
