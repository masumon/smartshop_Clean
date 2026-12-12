"""First-run Admin setup: fresh DB -> owner creates Admin, no demo."""
import os
import tempfile
import unittest

os.environ.setdefault("ENVIRONMENT", "development")


class FirstRunSetupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        from db import DatabaseManager
        self.db = DatabaseManager(os.path.join(self.tmp.name, "shop.db"))

    def tearDown(self):
        try:
            self.db.close()
        except Exception:
            pass
        self.tmp.cleanup()

    def test_fresh_db_needs_setup_and_creates_admin_once(self):
        from core.first_run import create_first_admin, needs_first_run_setup
        self.assertTrue(needs_first_run_setup(self.db))
        bad = create_first_admin("owner", "short", "short", db=self.db)
        self.assertFalse(bad["success"])
        mismatch = create_first_admin(
            "owner", "ShopOwner1!", "Different1!", db=self.db)
        self.assertFalse(mismatch["success"])
        ok = create_first_admin(
            "owner", "ShopOwner1!", "ShopOwner1!",
            full_name="Shop Owner", db=self.db)
        self.assertTrue(ok["success"], ok)
        self.assertFalse(needs_first_run_setup(self.db))
        again = create_first_admin(
            "other", "ShopOwner2!", "ShopOwner2!", db=self.db)
        self.assertFalse(again["success"])
        row = self.db.fetch_one(
            "SELECT u.username, r.name AS role FROM users u "
            "JOIN roles r ON u.role_id = r.id")
        self.assertEqual(row["username"], "owner")
        self.assertEqual(row["role"], "Admin")


if __name__ == "__main__":
    unittest.main()


class DesktopSecretsTest(unittest.TestCase):
    def test_frozen_install_secrets_generated_once_and_reused(self):
        import json
        from unittest import mock
        import main as app_main
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("API_SECRET_KEY", None)
                os.environ.pop("JWT_SECRET_KEY", None)
                path = app_main.ensure_desktop_secrets(tmp)
                first = json.loads(open(path, encoding="utf-8").read())
                self.assertGreaterEqual(len(first["API_SECRET_KEY"]), 32)
                self.assertGreaterEqual(len(first["JWT_SECRET_KEY"]), 32)
                self.assertNotEqual(first["API_SECRET_KEY"],
                                    first["JWT_SECRET_KEY"])
                self.assertEqual(os.environ["API_SECRET_KEY"],
                                 first["API_SECRET_KEY"])
                # Second run reuses the same per-shop secrets.
                os.environ.pop("API_SECRET_KEY", None)
                os.environ.pop("JWT_SECRET_KEY", None)
                app_main.ensure_desktop_secrets(tmp)
                second = json.loads(open(path, encoding="utf-8").read())
                self.assertEqual(first, second)
