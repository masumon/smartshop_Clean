"""Step 3 settings persistence: DB load on open, save -> reload roundtrip,
secrets never loaded/shown/saved plaintext, schema-variant tolerance.

Uses only a temporary database; never touches the real shop DB.
Needs a display for Tk (use xvfb-run headless).

Run: ENVIRONMENT=development xvfb-run -a python -m unittest test_step3_settings -v
"""
import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("ENVIRONMENT", "development")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import settings  # noqa: E402

ADMIN = {"role": "Admin"}  # role_has_permission: Admin has manage_settings
SECRET_KEYS = ("sms_api_key", "sms_api_secret", "bkash_app_key",
               "bkash_app_secret", "bkash_password", "smtp_password",
               "ai_api_key", "api_secret_key", "jwt_secret_key")
SECRET_VALUE = "typed-secret-must-not-persist-12345"
MODULE_ATTRS = ("SHOP_NAME", "SHOP_PHONE", "TAX_RATE", "ENABLE_TAX",
                "SMS_PROVIDER", "LOW_STOCK_ALERT", "THEME_COLOR")


def make_db(path):
    from db import DatabaseManager

    with mock.patch.dict(os.environ):
        os.environ.pop("ADMIN_PASSWORD", None)
        return DatabaseManager(db_path=path)


class SettingsPersistenceTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk

        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:  # headless without xvfb
            raise unittest.SkipTest(f"no display for Tk: {exc}")
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = make_db(Path(self._tmp.name) / "test.db")
        self._saved_module = {a: getattr(settings, a) for a in MODULE_ATTRS}
        self._saved_features = copy.deepcopy(settings.FEATURES)
        self._windows = []

    def tearDown(self):
        for win in self._windows:
            try:
                win.window.destroy()
            except Exception:
                pass
        for attr, value in self._saved_module.items():
            setattr(settings, attr, value)
        settings.FEATURES.clear()
        settings.FEATURES.update(self._saved_features)
        self.db.close()
        self._tmp.cleanup()

    def open_window(self, actor=ADMIN):
        from ui.ui_settings import SettingsWindow

        win = SettingsWindow(self.root, current_user=actor,
                             db_manager=self.db)
        win.window.withdraw()
        self._windows.append(win)
        return win

    @staticmethod
    def set_entry(win, key, value):
        entry = win.entries[key]
        entry.delete(0, "end")
        entry.insert(0, value)

    def db_rows(self):
        return self.db.fetch_all("SELECT * FROM settings") or []

    def assert_secrets_blank(self, win):
        for key in SECRET_KEYS:
            self.assertEqual(win.entries[key].get(), "", key)
            self.assertEqual(str(win.entries[key].cget("show")), "*", key)

    def assert_no_secret_in_db(self):
        for row in self.db_rows():
            for value in row.values():
                self.assertNotIn(SECRET_VALUE, str(value))
            key = row.get("key", row.get("setting_key"))
            self.assertNotIn(key, SECRET_KEYS)


class TestSaveReloadRoundtrip(SettingsPersistenceTestCase):
    def test_save_then_new_instance_loads_values_and_module(self):
        win = self.open_window()  # settings table does not exist yet
        self.assertIsNone(win.load_error)
        self.assert_secrets_blank(win)

        self.set_entry(win, "shop_name", "Roundtrip Shop")
        self.set_entry(win, "shop_phone", "+8801700000000")
        self.set_entry(win, "tax_rate", "7.5")
        self.set_entry(win, "low_stock_alert", "42")
        win.checkboxes["enable_tax"].set(True)
        win.checkboxes["feature_quotation"].set(False)
        win.combos["sms_provider"].set("custom")
        for key in SECRET_KEYS:
            self.set_entry(win, key, SECRET_VALUE)

        with mock.patch("ui.ui_settings.messagebox"):
            win.save_all_settings()

        # Typed secrets cleared back to masked/pending; never persisted.
        self.assert_secrets_blank(win)
        self.assert_no_secret_in_db()
        saved = {r["key"]: r["value"] for r in self.db_rows()}
        self.assertEqual(saved["shop_name"], "Roundtrip Shop")
        self.assertEqual(saved["enable_tax"], "True")
        self.assertEqual(saved["sms_provider"], "custom")

        # Simulate a fresh process: module back to unrelated defaults.
        settings.SHOP_NAME = "Unrelated Default"
        settings.TAX_RATE = 0.0
        settings.ENABLE_TAX = False
        settings.SMS_PROVIDER = "twilio"
        settings.LOW_STOCK_ALERT = 10
        settings.FEATURES["quotation"] = True
        win.window.destroy()
        self._windows.remove(win)

        reopened = self.open_window()
        self.assertIsNone(reopened.load_error)
        self.assertEqual(reopened.entries["shop_name"].get(), "Roundtrip Shop")
        self.assertEqual(reopened.entries["shop_phone"].get(), "+8801700000000")
        self.assertEqual(reopened.entries["tax_rate"].get(), "7.5")
        self.assertEqual(reopened.entries["low_stock_alert"].get(), "42")
        self.assertTrue(reopened.checkboxes["enable_tax"].get())
        self.assertFalse(reopened.checkboxes["feature_quotation"].get())
        self.assertEqual(reopened.combos["sms_provider"].get(), "custom")
        self.assert_secrets_blank(reopened)
        # Module mirrored from DB on open, with types coerced.
        self.assertEqual(settings.SHOP_NAME, "Roundtrip Shop")
        self.assertEqual(settings.TAX_RATE, 7.5)
        self.assertIs(settings.ENABLE_TAX, True)
        self.assertEqual(settings.SMS_PROVIDER, "custom")
        self.assertEqual(settings.LOW_STOCK_ALERT, 42)
        self.assertIs(settings.FEATURES["quotation"], False)

    def test_permission_gate_still_blocks_save_without_actor(self):
        win = self.open_window(actor=None)
        self.set_entry(win, "shop_name", "Should Not Save")
        with self.assertRaises(PermissionError):
            win.save_to_database()
        rows = [r for r in self.db_rows() if r.get("key") == "shop_name"]
        self.assertEqual(rows, [])


class TestSchemaVariants(SettingsPersistenceTestCase):
    def test_category_not_null_variant_loads_and_saves(self):
        # security/settings_db.py shape: category NOT NULL, type, locked...
        self.db.execute("""
            CREATE TABLE settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                key TEXT NOT NULL UNIQUE,
                value TEXT,
                type TEXT DEFAULT 'string',
                locked BOOLEAN DEFAULT 0,
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(category, key)
            )""")
        self.db.execute(
            "INSERT INTO settings (category, key, value, type) "
            "VALUES ('business', 'shop_name', 'Seeded Shop', 'string')")
        self.db.execute(
            "INSERT INTO settings (category, key, value, type) "
            "VALUES ('sms', 'sms_api_key', ?, 'string')", (SECRET_VALUE,))

        win = self.open_window()
        self.assertEqual(win.entries["shop_name"].get(), "Seeded Shop")
        self.assertEqual(settings.SHOP_NAME, "Seeded Shop")
        self.assert_secrets_blank(win)  # legacy secret row never shown

        self.set_entry(win, "shop_name", "Updated Shop")
        self.set_entry(win, "theme_color", "#123456")
        win.save_to_database()  # must not fail on category NOT NULL

        rows = {r["key"]: r for r in self.db_rows()}
        self.assertEqual(rows["shop_name"]["value"], "Updated Shop")
        self.assertEqual(rows["shop_name"]["category"], "business")  # kept
        self.assertEqual(rows["theme_color"]["value"], "#123456")
        self.assertTrue(rows["theme_color"]["category"])
        self.assert_no_secret_in_db()  # legacy plaintext secret scrubbed

        reopened = self.open_window()
        self.assertEqual(reopened.entries["shop_name"].get(), "Updated Shop")
        self.assertEqual(reopened.entries["theme_color"].get(), "#123456")
        self.assertEqual(settings.THEME_COLOR, "#123456")

    def test_minimal_key_value_variant(self):
        self.db.execute(
            "CREATE TABLE settings (key TEXT UNIQUE NOT NULL, value TEXT)")
        self.db.execute(
            "INSERT INTO settings (key, value) VALUES ('shop_name', 'Mini')")
        win = self.open_window()
        self.assertEqual(win.entries["shop_name"].get(), "Mini")
        self.set_entry(win, "shop_name", "Mini Updated")
        win.save_to_database()
        reopened = self.open_window()
        self.assertEqual(reopened.entries["shop_name"].get(), "Mini Updated")

    def test_setting_key_value_alias_variant(self):
        self.db.execute(
            "CREATE TABLE settings (id INTEGER PRIMARY KEY, "
            "setting_key TEXT UNIQUE, setting_value TEXT)")
        self.db.execute(
            "INSERT INTO settings (setting_key, setting_value) "
            "VALUES ('shop_name', 'Alias Shop')")
        win = self.open_window()
        self.assertEqual(win.entries["shop_name"].get(), "Alias Shop")
        self.set_entry(win, "shop_name", "Alias Updated")
        win.save_to_database()
        reopened = self.open_window()
        self.assertEqual(reopened.entries["shop_name"].get(), "Alias Updated")


if __name__ == "__main__":
    unittest.main()
