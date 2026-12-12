"""Step 8 UI wiring tests (worker D): sync status screen, dashboard
indicator, backup scheduler auto-start, day-end close button, due-sale
UI flow.

Pure-function tests run anywhere; the Tk tests need a display and are
skipped (not failed) when there is none — run under xvfb-run for the
full set.

Run: ENVIRONMENT=test python -m unittest test_step8_ui_wiring -v
     xvfb-run -a python -m unittest test_step8_ui_wiring -v   (full)

Uses only temporary databases, never the real shop DB.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("ENVIRONMENT", "test")
_TMP_ROOT = tempfile.mkdtemp(prefix="smartshop_step8_")
os.environ.setdefault("DATABASE_PATH",
                      os.path.join(_TMP_ROOT, "test.db"))
os.environ.setdefault("DATABASE_BACKUP_PATH",
                      os.path.join(_TMP_ROOT, "backups"))
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def make_db(path):
    from db import DatabaseManager

    with mock.patch.dict(os.environ):
        os.environ.pop("ADMIN_PASSWORD", None)
        return DatabaseManager(db_path=path)


class DummySync:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def _call(*args, **kwargs):
            self.calls.append((name, args))
        return _call


class TempDbTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test.db"
        self.db = make_db(self.db_path)
        self._engines = []
        import db as dbmod
        self._prev_legacy = dbmod._legacy_db_instance
        dbmod._legacy_db_instance = self.db
        from auth.permissions import reset_permission_manager
        reset_permission_manager()
        self._seed_roles_and_users()
        self._seed_catalog()

    def tearDown(self):
        for engine in getattr(self, "_engines", []):
            try:
                engine.close()
            except Exception:
                pass
        # Drop the shared expense-manager singleton: it binds the DB it
        # was first built with, and a stale one would point at this
        # test's (now closed) temp DB.
        try:
            import expense_module.expense as _exp
            _exp._expense_manager = None
        except Exception:
            pass
        from auth.permissions import reset_permission_manager
        import db as dbmod
        reset_permission_manager()
        dbmod._legacy_db_instance = self._prev_legacy
        self.db.close()
        self._tmp.cleanup()

    def _seed_roles_and_users(self):
        from auth.permissions import (
            DEFAULT_ROLE_PERMISSIONS, serialize_permissions)
        from utils import hash_password

        self.role_ids = {}
        for name in ("Admin", "Manager", "Cashier", "Viewer"):
            self.db.execute(
                "INSERT INTO roles (name, description, permissions)"
                " VALUES (?, ?, ?) ON CONFLICT(name) DO UPDATE SET"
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
        self.customer = self.db.execute(
            "INSERT INTO customers (name, phone) VALUES ('Rahim', '01700000001')")

    def real_engine(self):
        """The real Step 8 sync engine pointed at this test's temp DB
        (not the env DATABASE_PATH), so engine merges read the same
        rows the test seeds. Closed automatically in tearDown."""
        from cloud_sync.sync_engine import DataSyncEngine
        engine = DataSyncEngine(local_db_path=str(self.db_path))
        self._engines.append(engine)
        return engine

    def seed_queue(self):
        """2 pending, 1 sent, 1 failed (with error), 1 dead — in the
        Step 8 ``sync_outbox`` table (worker C), created via worker C's
        own ``ensure_outbox_table``."""
        from cloud_sync.outbox import ensure_outbox_table
        ensure_outbox_table(self.db.get_connection())
        rows = [
            ("SALE", "S1", "{}", "pending", "2026-12-11 09:00:00"),
            ("SALE", "S2", "{}", "pending", "2026-12-11 09:01:00"),
            ("SALE", "S3", '{"a":1}', "sent", "2026-12-11 10:00:00"),
            ("SALE", "S4", '{"error": "boom"}', "failed",
             "2026-12-11 10:05:00"),
            ("SALE", "S5", "{}", "dead", "2026-12-11 10:06:00"),
        ]
        for entity_type, entity_id, payload, status, created_at in rows:
            last_error = "boom" if status == "failed" else None
            self.db.execute(
                "INSERT INTO sync_outbox (entity_type, entity_id,"
                " payload_json, status, attempts, last_error, created_at,"
                " updated_at) VALUES (?, ?, ?, ?, 0, ?, ?, ?)",
                (entity_type, entity_id, payload, status, last_error,
                 created_at, created_at))

    def seed_legacy_queue(self):
        """Rows only in the legacy ``cloud_sync_queue`` table (no
        sync_outbox rows): the view must still count them."""
        self.db.execute(
            "INSERT INTO cloud_sync_queue (data_type, data_json, status,"
            " created_at) VALUES ('SALE', '{}', 'pending',"
            " '2026-12-11 09:00:00')")
        self.db.execute(
            "INSERT INTO cloud_sync_queue (data_type, data_json, status,"
            " created_at) VALUES ('SALE', '{\"error\": \"legacy-boom\"}',"
            " 'failed', '2026-12-11 10:05:00')")


# --------------------------------------------------------------------------
# Sync status view (pure, no Tk)
# --------------------------------------------------------------------------
class SyncStatusViewTests(TempDbTestCase):
    def test_empty_queue_is_all_zeros(self):
        from ui.ui_cloud_sync import get_sync_status_view
        view = get_sync_status_view(db=self.db,
                                    engine=self.real_engine())
        self.assertEqual(view["pending"], 0)
        self.assertEqual(view["sent"], 0)
        self.assertEqual(view["failed"], 0)
        self.assertEqual(view["dead"], 0)
        self.assertIsNone(view["last_error"])
        self.assertIsNone(view["last_sync_at"])
        self.assertEqual(view["bytes_sent"], 0)
        self.assertFalse(view["kill_switch"])
        self.assertTrue(view["engine_available"])
        self.assertEqual(view["status"], "ok")

    def test_seeded_queue_counts_and_last_error(self):
        from ui.ui_cloud_sync import get_sync_status_view
        self.seed_queue()
        view = get_sync_status_view(db=self.db,
                                    engine=self.real_engine())
        self.assertEqual(view["pending"], 2)
        self.assertEqual(view["sent"], 1)
        self.assertEqual(view["failed"], 1)
        self.assertEqual(view["dead"], 1)
        self.assertEqual(view["last_error"], "boom")
        self.assertEqual(view["last_sync_at"], "2026-12-11 10:00:00")
        self.assertEqual(view["bytes_sent"], len('{"a":1}'))

    def test_legacy_queue_rows_still_counted(self):
        from ui.ui_cloud_sync import get_sync_status_view
        self.seed_legacy_queue()
        view = get_sync_status_view(db=self.db,
                                    engine=self.real_engine())
        self.assertEqual(view["pending"], 1)
        self.assertEqual(view["failed"], 1)
        self.assertEqual(view["last_error"], "legacy-boom")

    def test_engine_status_merges_when_available(self):
        from ui.ui_cloud_sync import get_sync_status_view

        class FakeEngine:
            def get_sync_status(self):
                return {"status": "ok", "pending": 99,
                        "last_sync_at": "2026-12-11 11:00:00"}

        self.seed_queue()
        view = get_sync_status_view(db=self.db, engine=FakeEngine())
        self.assertTrue(view["engine_available"])
        self.assertEqual(view["status"], "ok")
        self.assertEqual(view["pending"], 99)
        self.assertEqual(view["last_sync_at"], "2026-12-11 11:00:00")
        # Keys the engine did not report still come from the queue.
        self.assertEqual(view["failed"], 1)

    def test_broken_engine_never_breaks_the_view(self):
        from ui.ui_cloud_sync import get_sync_status_view

        class BrokenEngine:
            def get_sync_status(self):
                raise RuntimeError("engine exploded")

        self.seed_queue()
        view = get_sync_status_view(db=self.db, engine=BrokenEngine())
        self.assertEqual(view["pending"], 2)
        self.assertEqual(view["failed"], 1)

    def test_no_status_engine_falls_back_to_queue(self):
        from ui.ui_cloud_sync import get_sync_status_view

        class NoStatusEngine:
            pass

        self.seed_queue()
        view = get_sync_status_view(db=self.db, engine=NoStatusEngine())
        self.assertEqual(view["pending"], 2)
        self.assertEqual(view["failed"], 1)
        self.assertEqual(view["status"], "has_failed")

    def test_dashboard_indicator_text(self):
        from ui.ui_cloud_sync import get_sync_indicator_text
        self.seed_queue()
        text = get_sync_indicator_text(db=self.db,
                                       engine=self.real_engine())
        self.assertIn("সিঙ্ক", text)
        self.assertIn("বাকি 2", text)
        self.assertIn("পাঠানো 1", text)


# --------------------------------------------------------------------------
# Kill-switch (pure, no Tk)
# --------------------------------------------------------------------------
class KillSwitchTests(TempDbTestCase):
    def test_default_off_then_toggle_flips_and_persists(self):
        from ui.ui_cloud_sync import get_kill_switch, toggle_kill_switch
        self.assertFalse(get_kill_switch(db=self.db))
        result = toggle_kill_switch(db=self.db)
        self.assertTrue(result["success"])
        self.assertTrue(result["kill_switch"])
        self.assertTrue(get_kill_switch(db=self.db))
        result = toggle_kill_switch(db=self.db)
        self.assertTrue(result["success"])
        self.assertFalse(result["kill_switch"])
        self.assertFalse(get_kill_switch(db=self.db))

    def test_cashier_cannot_toggle_but_admin_can(self):
        from ui.ui_cloud_sync import (
            get_kill_switch, toggle_kill_switch)
        denied = toggle_kill_switch(
            db=self.db, user_id=self.user_ids["cashier"])
        self.assertFalse(denied["success"])
        self.assertFalse(get_kill_switch(db=self.db))
        allowed = toggle_kill_switch(
            db=self.db, user_id=self.user_ids["admin"])
        self.assertTrue(allowed["success"], allowed)
        self.assertTrue(get_kill_switch(db=self.db))

    def test_env_override_reads_as_on(self):
        from ui.ui_cloud_sync import get_kill_switch
        self.assertFalse(get_kill_switch(db=self.db))
        with mock.patch.dict(os.environ, {"SYNC_KILL_SWITCH": "1"}):
            self.assertTrue(get_kill_switch(db=self.db))

    def test_toggle_actually_stops_the_real_engine(self):
        # The UI writes the SAME sync_control key the engine reads
        # (cloud_sync.kill_switch.CONTROL_KEY), so flipping the toggle
        # must flip what the real engine reports.
        from ui.ui_cloud_sync import get_sync_status_view, set_kill_switch
        engine = self.real_engine()
        before = get_sync_status_view(db=self.db, engine=engine)
        self.assertFalse(before["kill_switch"])
        self.assertEqual(before["status"], "ok")
        result = set_kill_switch(True, db=self.db)
        self.assertTrue(result["success"], result)
        after = get_sync_status_view(db=self.db, engine=engine)
        self.assertTrue(after["kill_switch"])
        self.assertEqual(after["status"], "sync_disabled")
        set_kill_switch(False, db=self.db)
        restored = get_sync_status_view(db=self.db, engine=engine)
        self.assertFalse(restored["kill_switch"])
        self.assertEqual(restored["status"], "ok")

    def test_retry_refused_while_kill_switch_on(self):
        from ui.ui_cloud_sync import retry_sync_now, set_kill_switch

        class FakeEngine:
            def trigger_sync(self):
                return {"success": True, "message": "synced"}

        set_kill_switch(True, db=self.db)
        result = retry_sync_now(db=self.db, engine=FakeEngine())
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "killed")

    def test_retry_without_engine_reports_connection_pending(self):
        from ui.ui_cloud_sync import retry_sync_now

        class NoTriggerEngine:
            pass

        result = retry_sync_now(db=self.db, engine=NoTriggerEngine())
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "connection_pending")

    def test_retry_calls_engine_trigger(self):
        from ui.ui_cloud_sync import retry_sync_now

        class FakeEngine:
            def __init__(self):
                self.triggered = 0

            def trigger_sync(self):
                self.triggered += 1
                return {"success": True, "message": "synced 3 rows"}

        engine = FakeEngine()
        result = retry_sync_now(db=self.db, engine=engine)
        self.assertTrue(result["success"])
        self.assertEqual(engine.triggered, 1)


# --------------------------------------------------------------------------
# Backup scheduler auto-start (pure, no Tk)
# --------------------------------------------------------------------------
class SchedulerAutoStartTests(unittest.TestCase):
    def setUp(self):
        import backup_module.scheduler as sched
        self.sched = sched
        self._prev_flag = sched._auto_start_attempted
        sched._auto_start_attempted = False
        try:
            sched.get_scheduler().stop()
        except Exception:
            pass

    def tearDown(self):
        try:
            self.sched.get_scheduler().stop()
        except Exception:
            pass
        self.sched._auto_start_attempted = self._prev_flag

    def test_import_time_start_skipped_in_test_env(self):
        with mock.patch.dict(os.environ, {"ENVIRONMENT": "test"}):
            self.sched._maybe_auto_start_on_import()
        self.assertFalse(self.sched._auto_start_attempted)
        self.assertFalse(self.sched.get_scheduler().running)

    def test_explicit_flag_starts_scheduler_in_test_env(self):
        with mock.patch.dict(os.environ, {
                "ENVIRONMENT": "test", "SMARTSHOP_AUTO_BACKUP": "1"}):
            self.sched._maybe_auto_start_on_import()
        self.assertTrue(self.sched._auto_start_attempted)
        self.assertTrue(self.sched.get_scheduler().running)

    def test_ensure_starts_once_and_second_call_is_noop(self):
        first = self.sched.ensure_auto_backup_started()
        self.assertTrue(first.get("success"), first)
        self.assertTrue(self.sched.get_scheduler().running)
        thread = self.sched.get_scheduler()._thread
        second = self.sched.ensure_auto_backup_started()
        self.assertTrue(second.get("success"), second)
        self.assertTrue(self.sched.get_scheduler().running)
        self.assertIs(self.sched.get_scheduler()._thread, thread)

    def test_ensure_creates_backup_dir(self):
        import settings
        from pathlib import Path
        backup_dir = Path(settings.DATABASE_BACKUP_DIR)
        self.sched.ensure_auto_backup_started()
        self.assertTrue(backup_dir.exists())


# --------------------------------------------------------------------------
# Day-end close via the UI function (pure, no Tk)
# --------------------------------------------------------------------------
class DayEndUiFunctionTests(TempDbTestCase):
    def test_close_empty_day_via_ui_function(self):
        from ui.ui_expenses import close_day_end, get_day_end_status
        result = close_day_end(self.db, None, 0,
                               self.user_ids["admin"])
        self.assertTrue(result["success"], result)
        self.assertEqual(get_day_end_status(self.db), "closed")

    def test_double_close_blocked_via_ui_function(self):
        from ui.ui_expenses import close_day_end
        first = close_day_end(self.db, None, 0, self.user_ids["admin"])
        self.assertTrue(first["success"], first)
        second = close_day_end(self.db, None, 0, self.user_ids["admin"])
        self.assertFalse(second["success"])
        self.assertEqual(second["error"], "already_closed")

    def test_close_with_real_sales_totals(self):
        from sale.sale import SaleManager
        from ui.ui_expenses import close_day_end
        mgr = SaleManager(db=self.db, sync=DummySync())
        result = mgr.create_sale(
            customer_id=self.customer, user_id=self.user_ids["cashier"],
            items=[{"product_id": self.pen, "quantity": 2}],
            paid_amount=200, payment_method="cash")
        self.assertTrue(result["success"], result)
        closed = close_day_end(self.db, None, 200,
                               self.user_ids["admin"])
        self.assertTrue(closed["success"], closed)
        summary = closed["summary"]
        self.assertEqual(float(summary["total_sales"]), 200.0)
        self.assertEqual(float(summary["cash_sales"]), 200.0)
        self.assertEqual(float(closed["closing"]["counted_cash"]), 200.0)

    def test_cashier_cannot_close_via_ui_function(self):
        from ui.ui_expenses import close_day_end
        result = close_day_end(self.db, None, 0,
                               self.user_ids["cashier"])
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "forbidden")


# --------------------------------------------------------------------------
# Tk tests — skipped without a display; run under xvfb-run for the full set
# --------------------------------------------------------------------------
def _widget_texts(widget):
    texts = []
    try:
        children = widget.winfo_children()
    except Exception:
        return texts
    for child in children:
        try:
            if child.winfo_class() in ("Button", "TButton"):
                texts.append((child, child.cget("text")))
            if child.winfo_class() == "Label":
                texts.append((child, child.cget("text")))
        except Exception:
            pass
        texts.extend(_widget_texts(child))
    return texts


def _find_button(widget, fragment):
    for child, text in _widget_texts(widget):
        if isinstance(text, str) and fragment in text:
            return child
    return None


class TkTestCase(TempDbTestCase):
    def setUp(self):
        super().setUp()
        try:
            import tkinter as tk
            self.root = tk.Tk()
            self.root.withdraw()
        except Exception as exc:
            self.tearDown()
            raise unittest.SkipTest(f"no display for Tk test: {exc}")
        self.addCleanup(self._destroy_root)

    def _destroy_root(self):
        try:
            self.root.update_idletasks()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass


class CloudSyncWindowTests(TkTestCase):
    def test_window_shows_real_counts_and_error(self):
        from ui.ui_cloud_sync import CloudSyncWindow
        self.seed_queue()
        win = CloudSyncWindow(self.root, db=self.db,
                              engine=self.real_engine())
        try:
            self.assertIn("বাকি 2", win._vars["counts_line"].get())
            self.assertIn("ব্যর্থ 1", win._vars["counts_line"].get())
            self.assertIn("মৃত 1", win._vars["counts_line"].get())
            self.assertEqual(win._vars["error_line"].get(), "boom")
            self.assertIn("2026-12-11 10:00:00",
                          win._vars["last_sync_line"].get())
            # Kill-switch off: the label says sync is running.
            self.assertIn("সিঙ্ক চালু আছে", win._vars["kill_line"].get())
        finally:
            win.window.destroy()

    def test_kill_switch_button_toggles(self):
        from ui.ui_cloud_sync import CloudSyncWindow, get_kill_switch
        engine = self.real_engine()
        win = CloudSyncWindow(self.root,
                              user_id=self.user_ids["admin"], db=self.db,
                              engine=engine)
        try:
            button = _find_button(win.window, "কিল-সুইচ")
            self.assertIsNotNone(button, "kill-switch button missing")
            # The handler pops a modal messagebox; mock it so the
            # test does not block waiting for a human to dismiss it.
            with mock.patch("ui.ui_cloud_sync.messagebox"):
                button.invoke()
                self.assertTrue(get_kill_switch(db=self.db))
                self.assertIn("বন্ধ আছে", win._vars["kill_line"].get())
                # The real engine must see the same switch state.
                self.assertTrue(engine.get_sync_status()["kill_switch"])
                button.invoke()
            self.assertFalse(get_kill_switch(db=self.db))
            self.assertFalse(engine.get_sync_status()["kill_switch"])
        finally:
            win.window.destroy()

    def test_retry_button_reports_connection_pending(self):
        from ui.ui_cloud_sync import CloudSyncWindow
        # Real engine, no online client configured, and a pending row
        # waiting: retry honestly reports connection pending (with an
        # empty outbox the engine would instead report "nothing to
        # sync", which is also honest but not what this test checks).
        self.seed_queue()
        win = CloudSyncWindow(self.root, db=self.db,
                              engine=self.real_engine())
        try:
            with mock.patch("ui.ui_cloud_sync.messagebox") as mbox:
                _find_button(win.window, "এখনই সিঙ্ক করুন").invoke()
            shown = (mbox.showwarning.call_args or mbox.showinfo.call_args)
            self.assertIsNotNone(shown)
            self.assertIn("সংযোগ বাকি", str(shown))
        finally:
            win.window.destroy()


class ExpensesWindowTests(TkTestCase):
    def test_day_end_button_opens_dialog_and_closes_day(self):
        from expense_module.expense import ExpenseManager
        from ui.ui_expenses import ExpensesWindow, get_day_end_status
        from tkinter import messagebox as _mbox
        win = ExpensesWindow(self.root,
                             user_id=self.user_ids["admin"], db=self.db,
                             expense_manager=ExpenseManager(db=self.db))
        try:
            button = _find_button(win.window, "দিনের হিসাব বন্ধ")
            self.assertIsNotNone(button, "day-end close button missing")
            # The dialog is a Toplevel child of the expenses window.
            before = set(win.window.winfo_children())
            button.invoke()
            after = [w for w in win.window.winfo_children()
                     if w not in before]
            self.assertEqual(len(after), 1,
                             "close dialog did not open")
            dialog = after[0]
            self.assertIn("দিনের হিসাব", dialog.title())
            # Fill counted cash 0 and press the dialog's close button.
            close_btn = _find_button(dialog, "দিনের হিসাব বন্ধ করুন")
            self.assertIsNotNone(close_btn, "dialog close button missing")
            with mock.patch("ui.ui_expenses.messagebox") as mbox:
                close_btn.invoke()
            self.assertTrue(mbox.showinfo.called, mbox.mock_calls)
            self.assertEqual(get_day_end_status(self.db), "closed")
            self.assertEqual(win.day_end_status_label.cget("text"),
                             "বন্ধ হয়েছে")
        finally:
            win.window.destroy()

    def test_expenses_window_shows_open_status_before_close(self):
        from expense_module.expense import ExpenseManager
        from ui.ui_expenses import ExpensesWindow
        win = ExpensesWindow(self.root,
                             user_id=self.user_ids["admin"], db=self.db,
                             expense_manager=ExpenseManager(db=self.db))
        try:
            self.assertEqual(win.day_end_status_label.cget("text"), "খোলা")
        finally:
            win.window.destroy()


class ManagerSingletonDbBindingTests(TempDbTestCase):
    """Regression: the product/customer manager singletons must not pin
    the first DatabaseManager they ever saw. They used to cache
    ``get_db()`` at construction, so after an earlier test's temp DB
    was closed and its directory deleted, the sales window's post-sale
    product reload failed with 'unable to open database file' even
    though the sale itself had succeeded (full-suite-only flake in
    ``test_due_sale_completes_from_ui``). Uninjected managers follow
    the current ``get_db()``; injected ones stay pinned."""

    def test_uninjected_managers_follow_current_db(self):
        import customer.customer as cust_mod
        import db as dbmod
        import product.product as prod_mod

        prev_pm = prod_mod._product_manager
        prev_cm = cust_mod._customer_manager
        prod_mod._product_manager = None
        cust_mod._customer_manager = None
        self.addCleanup(setattr, prod_mod, "_product_manager", prev_pm)
        self.addCleanup(setattr, cust_mod, "_customer_manager", prev_cm)

        pm = prod_mod.get_product_manager()
        cm = cust_mod.get_customer_manager()
        self.assertIs(pm.db, self.db)
        self.assertIs(cm.db, self.db)
        self.assertEqual([p["name"] for p in pm.get_all_products()],
                         ["Pen"])

        # Swap the live DB the way another test module does, then
        # delete this test's DB directory under the singletons.
        with tempfile.TemporaryDirectory() as other_dir:
            other_db = make_db(Path(other_dir) / "test.db")
            try:
                dbmod._legacy_db_instance = other_db
                self.assertIs(pm.db, other_db)
                self.assertIs(cm.db, other_db)
                self.assertEqual(pm.get_all_products(), [])
            finally:
                dbmod._legacy_db_instance = self.db
                other_db.close()

        # An explicitly injected DB stays pinned across swaps.
        pinned = prod_mod.ProductManager(db=self.db)
        with tempfile.TemporaryDirectory() as other_dir:
            other_db = make_db(Path(other_dir) / "test.db")
            try:
                dbmod._legacy_db_instance = other_db
                self.assertIs(pinned.db, self.db)
            finally:
                dbmod._legacy_db_instance = self.db
                other_db.close()


class SalesWindowDueTests(TkTestCase):
    def test_due_sale_completes_from_ui(self):
        from sale.sale import SaleManager
        from ui.ui_sales import SalesWindow
        win = SalesWindow(self.root)
        try:
            win.sale_manager = SaleManager(db=self.db, sync=DummySync())

            class _LoginStub:
                def get_current_user(self):
                    return {"id": self.user_id}

            stub = _LoginStub()
            stub.user_id = self.user_ids["cashier"]
            win.login_manager = stub

            win.cart.add_item(self.pen, "Pen", 100, 2)
            win.payment_method.set("বাকি")
            win.paid_var.set("0")
            win.discount_var.set("0")
            with mock.patch("ui.ui_sales.messagebox") as mbox:
                win.complete_sale()
            self.assertTrue(mbox.showinfo.called, mbox.mock_calls)
            self.assertFalse(mbox.showerror.called, mbox.mock_calls)
            self.assertFalse(mbox.showwarning.called, mbox.mock_calls)
            sales = self.db.fetch_all("SELECT * FROM sales")
            self.assertEqual(len(sales), 1)
            self.assertEqual(float(sales[0]["due_amount"]), 200.0)
            self.assertEqual(float(sales[0]["paid_amount"]), 0.0)
            self.assertEqual(sales[0]["payment_method"], "due")
            self.assertEqual(win.cart.get_items(), [])

        finally:
            win.window.destroy()

    def test_mobile_sale_completes_from_ui(self):
        from sale.sale import SaleManager
        from ui.ui_sales import SalesWindow
        win = SalesWindow(self.root)
        try:
            win.sale_manager = SaleManager(db=self.db, sync=DummySync())

            class _LoginStub:
                def get_current_user(self):
                    return {"id": self.user_id}

            stub = _LoginStub()
            stub.user_id = self.user_ids["cashier"]
            win.login_manager = stub

            win.cart.add_item(self.pen, "Pen", 100, 1)
            win.payment_method.set("মোবাইল")
            win.paid_var.set("100")
            win.discount_var.set("0")
            with mock.patch("ui.ui_sales.messagebox") as mbox:
                win.complete_sale()
            self.assertTrue(mbox.showinfo.called, mbox.mock_calls)
            sales = self.db.fetch_all("SELECT * FROM sales")
            self.assertEqual(len(sales), 1)
            self.assertEqual(sales[0]["payment_method"], "mobile_banking")
        finally:
            win.window.destroy()


class DashboardSyncIndicatorTests(TkTestCase):
    def test_dashboard_footer_shows_sync_indicator(self):
        from ui.screen_dashboard import DashboardScreen
        self.seed_queue()
        dash = DashboardScreen(self.root, user_role="admin",
                               db=self.db, engine=self.real_engine())
        try:
            self.assertTrue(hasattr(dash, "sync_status_label"))
            text = dash.sync_status_label.cget("text")
            self.assertIn("সিঙ্ক", text)
            self.assertIn("বাকি 2", text)
        finally:
            pass  # root destroyed by tearDown


if __name__ == "__main__":
    unittest.main(verbosity=2)
