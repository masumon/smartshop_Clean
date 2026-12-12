"""Step 3 fixes: honest quotation pending + product barcode guards.

Uses only a temporary database; never touches the real shop DB.

Run: ENVIRONMENT=development python -m unittest test_step3_fixes -v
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


class TestQuotationHonestPending(unittest.TestCase):
    def test_print_quotation_not_fake_success(self):
        from quotation_module.quotation_print import print_quotation

        result = print_quotation(123)
        self.assertIs(result["success"], False)
        self.assertEqual(result["status"], "connection_pending")
        self.assertIn("pending", result["message"].lower())

    def test_show_quotation_form_not_pass_only(self):
        from quotation_module.quotation_ui import show_quotation_form

        result = show_quotation_form()
        self.assertIsNotNone(result)
        self.assertIs(result["success"], False)
        self.assertEqual(result["status"], "connection_pending")
        self.assertIn("pending", result["message"].lower())


class TestProductBarcodeGuards(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        db_path = Path(self._tmp.name) / "test.db"
        from db import DatabaseManager

        # Fail-closed first-run admin: no ADMIN_PASSWORD -> no admin created.
        with mock.patch.dict(os.environ):
            os.environ.pop("ADMIN_PASSWORD", None)
            self.db = DatabaseManager(db_path=db_path)

        from product.product import ProductManager

        # Inject the temp DB: ProductManager resolves get_db() lazily
        # per access when db is not injected, so patching get_db only
        # during construction would send later calls to the default DB.
        self.manager = ProductManager(db=self.db)

    def tearDown(self):
        self.db.close()
        self._tmp.cleanup()

    def barcode_of(self, product_id):
        row = self.db.fetch_one(
            "SELECT barcode FROM products WHERE id = ?", (product_id,)
        )
        return row["barcode"]

    def test_two_no_barcode_products_succeed_and_store_null(self):
        first = self.manager.add_product("পণ্য এক", 100, 5, barcode="")
        second = self.manager.add_product("পণ্য দুই", 200, 3, barcode="   ")
        third = self.manager.create_product(
            name="পণ্য তিন", sale_price=300, stock_quantity=2, barcode=""
        )
        for result in (first, second, third):
            self.assertTrue(result["success"], result)
            self.assertIsNone(self.barcode_of(result["product_id"]))

    def test_duplicate_barcode_fails_gracefully_not_crash(self):
        first = self.manager.add_product("পণ্য এক", 100, 5, barcode="123456")
        self.assertTrue(first["success"], first)

        dup_add = self.manager.add_product("পণ্য দুই", 200, 3, barcode="123456")
        self.assertFalse(dup_add["success"])
        self.assertIn("বারকোড", dup_add["message"])

        dup_create = self.manager.create_product(
            name="পণ্য তিন", sale_price=300, stock_quantity=2, barcode="123456"
        )
        self.assertFalse(dup_create["success"])
        self.assertIn("বারকোড", dup_create["message"])

        other = self.manager.add_product("পণ্য চার", 400, 1, barcode="999999")
        self.assertTrue(other["success"], other)
        dup_update = self.manager.update_product(
            other["product_id"], barcode="123456"
        )
        self.assertFalse(dup_update["success"])
        self.assertIn("বারকোড", dup_update["message"])
        # Failed update must not have changed the stored barcode.
        self.assertEqual(self.barcode_of(other["product_id"]), "999999")

    def test_update_clearing_barcode_stores_null(self):
        created = self.manager.add_product("পণ্য এক", 100, 5, barcode="123456")
        self.assertTrue(created["success"], created)
        cleared = self.manager.update_product(created["product_id"], barcode="")
        self.assertTrue(cleared["success"], cleared)
        self.assertIsNone(self.barcode_of(created["product_id"]))


if __name__ == "__main__":
    unittest.main()
