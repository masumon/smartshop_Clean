"""Step 3 DB foundation tests: WAL/FK/busy_timeout, indexes, idempotent
migrations, audit log, Decimal money. Uses only temporary databases.

Run: ENVIRONMENT=development python -m unittest test_step3_db -v
"""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

os.environ.setdefault("ENVIRONMENT", "development")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

REQUIRED_INDEXES = {
    "idx_products_barcode", "idx_products_name", "idx_customers_phone",
    "idx_sales_created_at", "idx_sales_invoice_no", "idx_sale_items_sale_id",
    "idx_users_username",
}
USER_AUTH_COLUMNS = {
    "must_change_password", "failed_login_attempts", "locked_until",
    "last_login_at",
}


def make_db(path):
    from db import DatabaseManager

    # Fail-closed first-run admin: no ADMIN_PASSWORD -> no admin created.
    with mock.patch.dict(os.environ):
        os.environ.pop("ADMIN_PASSWORD", None)
        return DatabaseManager(db_path=path)


class TempDbTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test.db"
        self.db = make_db(self.db_path)

    def tearDown(self):
        self.db.close()
        self._tmp.cleanup()

    def pragma(self, name):
        row = self.db.fetch_one(f"PRAGMA {name}")
        # PRAGMA busy_timeout reports its column as "timeout".
        return row[name] if name in row else row["timeout"]


class TestPragmasAndIndexes(TempDbTestCase):
    def test_wal_foreign_keys_busy_timeout(self):
        self.assertEqual(str(self.pragma("journal_mode")).lower(), "wal")
        self.assertEqual(self.pragma("foreign_keys"), 1)
        self.assertGreaterEqual(self.pragma("busy_timeout"), 5000)

    def test_required_indexes_exist(self):
        rows = self.db.fetch_all(
            "SELECT name FROM sqlite_master WHERE type='index'"
        )
        self.assertTrue(REQUIRED_INDEXES <= {r["name"] for r in rows})

    def test_foreign_keys_actually_enforced(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute(
                "INSERT INTO sale_items (sale_id, product_id, quantity,"
                " unit_price, total_price) VALUES (99999, 99999, 1, 1, 1)"
            )

    def test_no_default_admin_fail_closed(self):
        self.assertEqual(
            self.db.fetch_one("SELECT COUNT(*) AS c FROM users")["c"], 0
        )


class TestIdempotentMigrations(TempDbTestCase):
    def test_init_twice_and_reopen(self):
        from db import CURRENT_SCHEMA_VERSION, DatabaseManager

        self.db.init_database()
        self.db.init_database()
        self.assertEqual(self.db.get_schema_version(), CURRENT_SCHEMA_VERSION)
        self.assertEqual(self.pragma("user_version"), CURRENT_SCHEMA_VERSION)
        self.assertEqual(
            self.db.fetch_one("SELECT COUNT(*) AS c FROM schema_version")["c"], 1
        )
        cols = {r["name"] for r in self.db.fetch_all("PRAGMA table_info(users)")}
        self.assertTrue(USER_AUTH_COLUMNS <= cols)
        # Reopening the same file (fresh connection) also migrates cleanly.
        self.db.close()
        with mock.patch.dict(os.environ):
            os.environ.pop("ADMIN_PASSWORD", None)
            self.db = DatabaseManager(db_path=self.db_path)
        self.assertEqual(str(self.pragma("journal_mode")).lower(), "wal")
        self.assertEqual(self.db.get_schema_version(), CURRENT_SCHEMA_VERSION)

    def test_legacy_db_upgraded_data_preserved(self):
        legacy = Path(self._tmp.name) / "legacy.db"
        conn = sqlite3.connect(legacy)
        conn.execute(
            "CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT UNIQUE"
            " NOT NULL, password TEXT NOT NULL, full_name TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO users (username, password, full_name)"
            " VALUES ('owner', 'x', 'Owner')"
        )
        conn.commit()
        conn.close()

        db = make_db(legacy)
        try:
            db.init_database()  # second run must also succeed
            user = db.fetch_one("SELECT * FROM users WHERE username='owner'")
            self.assertEqual(user["full_name"], "Owner")
            self.assertEqual(user["must_change_password"], 0)
            self.assertEqual(user["failed_login_attempts"], 0)
            self.assertIsNone(user["locked_until"])
            self.assertIsNone(user["last_login_at"])
            tables = {r["name"] for r in db.fetch_all(
                "SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({"audit_log", "schema_version"} <= tables)
        finally:
            db.close()

    def test_tools_and_sql_migrations_idempotent(self):
        from run_migrations import run_migrations
        from tools.db_migration import run_migration

        for _ in range(2):
            self.assertTrue(run_migration("v2", db=self.db)["success"])
            self.assertTrue(run_migration("step3", db=self.db)["success"])
            self.assertTrue(run_migrations(db=self.db))
        # Step 1 honesty preserved: v1/v3 still report pending, never fake.
        for version in ("v1", "v3"):
            result = run_migration(version, db=self.db)
            self.assertFalse(result["success"])
            self.assertEqual(result["status"], "connection_pending")


class TestAuditLog(TempDbTestCase):
    def test_record_and_read_via_manager_and_raw_connection(self):
        from core.audit import record_audit

        self.assertTrue(record_audit(
            self.db, 7, "sale.create", "sale", 42, {"total": "100.50"}
        ))
        row = self.db.fetch_one("SELECT * FROM audit_log ORDER BY id DESC")
        self.assertEqual(row["user_id"], 7)
        self.assertEqual(row["action"], "sale.create")
        self.assertEqual(row["entity"], "sale")
        self.assertEqual(row["entity_id"], "42")
        self.assertEqual(json.loads(row["details"]), {"total": "100.50"})

        raw = sqlite3.connect(self.db_path)
        try:
            self.assertTrue(record_audit(raw, None, "login", "user", "7"))
            count = raw.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
            self.assertEqual(count, 2)
        finally:
            raw.close()

    def test_record_audit_never_raises(self):
        from core.audit import record_audit

        self.assertFalse(record_audit(object(), 1, "x", "y"))
        self.assertFalse(record_audit(None, 1, "x", "y"))
        self.assertFalse(record_audit(self.db, 1, "", "y"))
        closed = sqlite3.connect(Path(self._tmp.name) / "closed.db")
        closed.close()
        self.assertFalse(record_audit(closed, 1, "x", "y"))


class TestLoyaltyTransactions(TempDbTestCase):
    """loyalty_transactions ledger: exists, matches balance, atomic."""

    def setUp(self):
        super().setUp()
        from loyalty_module.loyalty import LoyaltyManager

        self.loyalty = LoyaltyManager(db=self.db)
        self.customer_id = self.db.execute(
            "INSERT INTO customers (name, phone, loyalty_points)"
            " VALUES ('Test Customer', '01700000000', 0)"
        )

    def balance(self):
        return self.db.fetch_one(
            "SELECT loyalty_points FROM customers WHERE id = ?",
            (self.customer_id,),
        )["loyalty_points"]

    def ledger(self):
        return self.db.fetch_all(
            "SELECT * FROM loyalty_transactions WHERE customer_id = ?"
            " ORDER BY id",
            (self.customer_id,),
        )

    def test_table_columns_and_indexes_exist_idempotently(self):
        self.db.init_database()  # migration re-run must not fail/duplicate
        tables = {r["name"] for r in self.db.fetch_all(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertIn("loyalty_transactions", tables)
        cols = {r["name"] for r in self.db.fetch_all(
            "PRAGMA table_info(loyalty_transactions)")}
        self.assertTrue(
            {"id", "customer_id", "points", "transaction_type",
             "description", "created_at"} <= cols
        )
        indexes = {r["name"] for r in self.db.fetch_all(
            "SELECT name FROM sqlite_master WHERE type='index'")}
        self.assertTrue(
            {"idx_loyalty_transactions_customer_id",
             "idx_loyalty_transactions_created_at",
             "idx_loyalty_transactions_type"} <= indexes
        )
        fks = self.db.fetch_all(
            "PRAGMA foreign_key_list(loyalty_transactions)")
        self.assertTrue(any(
            fk["table"] == "customers" and fk["from"] == "customer_id"
            for fk in fks
        ))

    def test_add_redeem_ledger_sums_match_balance(self):
        self.assertEqual(
            self.loyalty.add_points(self.customer_id, 100, "sale"),
            {"success": True, "points": 100},
        )
        self.assertEqual(
            self.loyalty.add_points(self.customer_id, 50),
            {"success": True, "points": 150},
        )
        self.assertEqual(
            self.loyalty.redeem_points(self.customer_id, 30),
            {"success": True, "points": 120},
        )
        self.assertEqual(self.balance(), 120)
        self.assertEqual(self.loyalty.get_customer_points(self.customer_id), 120)
        rows = self.ledger()
        self.assertEqual(
            [(r["transaction_type"], r["points"]) for r in rows],
            [("earn", 100), ("earn", 50), ("redeem", 30)],
        )
        earn = sum(r["points"] for r in rows
                   if r["transaction_type"] == "earn")
        redeem = sum(r["points"] for r in rows
                     if r["transaction_type"] == "redeem")
        self.assertEqual((earn, redeem), (150, 30))
        self.assertEqual(earn - redeem, self.balance())
        self.assertEqual(rows[0]["description"], "sale")
        self.assertTrue(all(r["created_at"] for r in rows))

    def test_redeem_too_many_fails_unchanged(self):
        self.loyalty.add_points(self.customer_id, 40)
        result = self.loyalty.redeem_points(self.customer_id, 41)
        self.assertFalse(result["success"])
        self.assertEqual(self.balance(), 40)
        rows = self.ledger()
        self.assertEqual(len(rows), 1)
        self.assertEqual(
            (rows[0]["transaction_type"], rows[0]["points"]), ("earn", 40))

    def test_failed_ledger_insert_rolls_back_points(self):
        # Force the ledger insert to fail after the balance update;
        # the single transaction must roll the points back too.
        self.loyalty.add_points(self.customer_id, 40)
        self.db.execute(
            "CREATE TRIGGER fail_loyalty_insert"
            " BEFORE INSERT ON loyalty_transactions"
            " BEGIN SELECT RAISE(ABORT, 'forced failure'); END"
        )
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                self.loyalty.add_points(self.customer_id, 10)
            with self.assertRaises(sqlite3.IntegrityError):
                self.loyalty.redeem_points(self.customer_id, 10)
        finally:
            self.db.execute("DROP TRIGGER fail_loyalty_insert")
        self.assertEqual(self.balance(), 40)
        self.assertEqual(len(self.ledger()), 1)


class TestMoney(unittest.TestCase):
    def test_decimal_exactness_and_rounding(self):
        from core.money import quantize_bdt, sum_money, to_decimal

        self.assertEqual(to_decimal(0.1) + to_decimal(0.2), Decimal("0.3"))
        self.assertEqual(sum_money([0.1, 0.2]), Decimal("0.30"))
        self.assertEqual(quantize_bdt("2.675"), Decimal("2.68"))
        self.assertEqual(quantize_bdt("1.005"), Decimal("1.01"))
        self.assertEqual(quantize_bdt(None), Decimal("0.00"))
        with self.assertRaises(ValueError):
            to_decimal("not-money")
        with self.assertRaises(ValueError):
            to_decimal(float("nan"))

    def test_utils_legacy_api_decimal_backed(self):
        from utils import (
            calculate_percentage, format_currency, parse_currency, round_amount,
        )

        self.assertEqual(format_currency(1234.5), "৳ 1,234.50")
        self.assertEqual(format_currency("2.675"), "৳ 2.68")
        self.assertEqual(format_currency(None), "৳ 0.00")
        self.assertEqual(format_currency("junk"), "৳ 0.00")
        self.assertEqual(parse_currency("৳ 1,234.50"), 1234.5)
        self.assertEqual(parse_currency("-50.25"), -50.25)
        self.assertEqual(parse_currency(""), 0.0)
        self.assertEqual(parse_currency("junk"), 0.0)
        self.assertEqual(round_amount(2.675), 2.68)
        self.assertEqual(calculate_percentage(200, 10), 20.0)


if __name__ == "__main__":
    unittest.main()
