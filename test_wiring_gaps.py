"""Wiring-gap tests: ABO summary builder + day-end enqueue + manual
push entry, external-queue startup draining, legacy sms_module
repoint to notification_module.sms_notifier.

No network: fake transports only, temporary databases only, ABO in
TEST/unconfigured mode (honest connection_pending, never live).
"""
import os
import sys
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

os.environ.setdefault("ENVIRONMENT", "test")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

TODAY = date.today()
SMS_ENV = dict(SMS_PROVIDER="generic",
               SMS_API_URL="https://gateway.example/send",
               SMS_API_KEY="test-key", SMS_SENDER_ID="SHOP")
def clean_env(**values):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("SMS_", "ABO_SYNC_",
                                "EXTERNAL_QUEUE_"))}
    env.update(values)
    return mock.patch.dict(os.environ, env, clear=True)


class FakeSmsTransport:
    def __init__(self):
        self.calls = []

    def __call__(self, method, url, headers=None, json_body=None,
                 form_body=None):
        self.calls.append((method, url, json_body or form_body))
        return 200, {"message_id": "m-test"}


class ShopDbTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.db_path = Path(self._tmp.name) / "shop.db"
        from db import DatabaseManager
        with mock.patch.dict(os.environ):
            os.environ.pop("ADMIN_PASSWORD", None)
            self.db = DatabaseManager(db_path=self.db_path)
        self.addCleanup(self.db.close)
        import db as dbmod
        self._prev = dbmod._legacy_db_instance
        dbmod._legacy_db_instance = self.db
        self.addCleanup(setattr, dbmod, "_legacy_db_instance", self._prev)
        from auth.permissions import reset_permission_manager
        reset_permission_manager()
        self.addCleanup(reset_permission_manager)

    def seed(self):
        from auth.role import RoleManager
        from auth.user import UserManager
        RoleManager(self.db).ensure_default_roles()
        um = UserManager(self.db)
        admin = um.create_user("admin1", "TempPass#123", "Admin",
                               role="Admin")["user_id"]
        manager = um.create_user("mgr1", "TempPass#123", "Mgr",
                                 role="Manager")["user_id"]
        p1 = self.db.execute(
            "INSERT INTO products (barcode, name, purchase_price,"
            " sale_price, stock_quantity, low_stock_alert, is_active)"
            " VALUES ('BC1', 'Pen', 60, 100, 50, 10, 1)")
        self.db.execute(
            "INSERT INTO products (barcode, name, purchase_price,"
            " sale_price, stock_quantity, low_stock_alert, is_active)"
            " VALUES ('BC2', 'Notebook', 200, 350, 5, 10, 1)")
        self.db.execute(
            "INSERT INTO products (barcode, name, purchase_price,"
            " sale_price, stock_quantity, low_stock_alert, is_active)"
            " VALUES ('BC3', 'Gone', 10, 20, 0, 10, 1)")
        # Net 900 after 100 discount, 100 due; 1 of 10 pens returned
        # (returned value already netted out of total_amount upstream).
        sale = self.db.execute(
            "INSERT INTO sales (invoice_no, user_id, total_amount,"
            " discount, tax, paid_amount, due_amount, payment_method,"
            " status, created_at) VALUES ('INV-W1', ?, 900, 100, 0,"
            " 800, 100, 'cash', 'partially_returned', ?)",
            (admin, f"{TODAY.isoformat()} 12:00:00"))
        self.db.execute(
            "INSERT INTO sale_items (sale_id, product_id, quantity,"
            " unit_price, total_price, discount, returned_quantity)"
            " VALUES (?, ?, 10, 100, 1000, 0, 1)", (sale, p1))
        self.db.execute(
            "INSERT INTO expenses (expense_no, description, amount,"
            " payment_method, user_id, expense_date) VALUES"
            " ('EXP-W1', 'rent', 100, 'cash', ?, ?)",
            (manager, TODAY.isoformat()))
        self.db.execute(
            "INSERT INTO services (service_no, status, created_at)"
            " VALUES ('SVC-W1', 'received', ?)",
            (f"{TODAY.isoformat()} 12:00:00",))
        return admin, manager


class TestAboBuilder(ShopDbTestCase):
    def test_build_summaries_from_real_aggregates(self):
        self.seed()
        from abo_integration.builder import build_summaries
        s = build_summaries(self.db, TODAY.isoformat())
        self.assertEqual(set(s), {"daily_sales", "day_end",
                                  "stock_summary", "dashboard"})
        daily = s["daily_sales"]
        self.assertEqual(daily["sales_count"], 1)
        self.assertEqual(daily["net_amount"], "900.00")
        self.assertEqual(daily["discount_amount"], "100.00")
        self.assertEqual(daily["gross_amount"], "1000.00")
        self.assertEqual(daily["due_amount"], "100.00")
        self.assertEqual(daily["returns_count"], 1)
        self.assertEqual(daily["returns_amount"], "100.00")
        day_end = s["day_end"]
        self.assertEqual(day_end["cash_amount"], "800.00")
        self.assertEqual(day_end["expenses_amount"], "100.00")
        # profit = 900 - COGS(10*60) - 100
        self.assertEqual(day_end["profit_amount"], "200.00")
        stock = s["stock_summary"]
        self.assertEqual(stock["products_count"], 3)
        self.assertEqual(stock["low_stock_count"], 1)   # notebook 5<=10
        self.assertEqual(stock["out_of_stock_count"], 1)
        self.assertEqual(stock["stock_value_amount"], "4000.00")
        dash = s["dashboard"]
        self.assertEqual(dash["today_sales_count"], 1)
        self.assertEqual(dash["today_net_amount"], "900.00")
        self.assertEqual(dash["month_net_amount"], "900.00")
        self.assertEqual(dash["total_due_amount"], "100.00")
        self.assertEqual(dash["low_stock_count"], 2)  # dashboard conv.
        self.assertEqual(dash["pending_service_count"], 1)

    def test_enqueue_dedup_and_manual_push_pending(self):
        self.seed()
        from abo_integration.builder import (enqueue_day_summaries,
                                             push_once_manual)
        from abo_integration.config import AboConfig
        from abo_integration.engine import AboSyncEngine
        calls = []

        def transport(*a):
            calls.append(a)
            return 200, {}

        with clean_env():  # no ABO config: TEST mode, unconfigured
            engine = AboSyncEngine(str(self.db_path), config=AboConfig(),
                                   transport=transport)
            self.addCleanup(engine.close)
            first = enqueue_day_summaries(self.db, TODAY.isoformat(),
                                          engine=engine)
            self.assertTrue(first["success"], first)
            self.assertEqual(engine.status()["pending"], 4)
            second = enqueue_day_summaries(self.db, TODAY.isoformat(),
                                           engine=engine)
            self.assertTrue(all(r["status"] == "duplicate"
                                for r in second["results"].values()))
            self.assertEqual(engine.status()["pending"], 4)
            result = push_once_manual(db=self.db,
                                      day=TODAY.isoformat(),
                                      engine=engine)
            self.assertFalse(result["success"])
            self.assertEqual(result["status"], "connection_pending")
            self.assertEqual(engine.status()["pending"], 4)  # kept
            self.assertEqual(calls, [])  # no network in TEST/pending

    def test_cli_enqueue_only(self):
        self.seed()
        from abo_integration.builder import main as abo_main
        with clean_env():
            rc = abo_main(["--db", str(self.db_path),
                           "--day", TODAY.isoformat(),
                           "--enqueue-only"])
        self.assertEqual(rc, 0)
        row = self.db.fetch_one(
            "SELECT COUNT(*) AS n FROM abo_outbox WHERE status='pending'")
        self.assertEqual(row["n"], 4)


class TestDayEndAboHook(ShopDbTestCase):
    def managers(self, **kw):
        from auth.permissions import PermissionManager
        from expense_module.day_end import DayEndManager
        return DayEndManager(db=self.db,
                             permission_manager=PermissionManager(self.db),
                             **kw)

    def test_close_enqueues_summaries(self):
        _admin, manager = self.seed()
        with clean_env():
            result = self.managers().close_day_end(
                TODAY.isoformat(), 700, manager)
        self.assertTrue(result["success"], result)
        self.assertTrue(result["abo"]["success"], result["abo"])
        row = self.db.fetch_one(
            "SELECT COUNT(*) AS n FROM abo_outbox WHERE status='pending'")
        self.assertEqual(row["n"], 4)

    def test_close_survives_broken_abo_and_disabled_hook(self):
        _admin, manager = self.seed()

        class Broken:
            def enqueue_summary(self, kind, data):
                raise RuntimeError("boom")

        # enqueue_day_summaries -> engine.enqueue_summary raising is
        # caught per-kind? No: engine contract is never-raise; a
        # broken injected engine must still not break closing.
        result = self.managers(abo_engine=Broken()).close_day_end(
            TODAY.isoformat(), 700, manager)
        self.assertTrue(result["success"], result)
        self.assertFalse(result["abo"]["success"])

        yesterday = (TODAY - timedelta(days=1)).isoformat()
        result = self.managers(abo_enqueue=False).close_day_end(
            yesterday, 0, manager)
        self.assertTrue(result["success"], result)
        self.assertEqual(result["abo"]["status"], "disabled")


class TestExternalQueueDrain(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.qpath = str(Path(self._tmp.name) / "q.db")
        from notification_module import external_queue
        self.eq = external_queue
        self.addCleanup(external_queue.stop_queue_drainer)

    def test_drain_once_done_pending_empty(self):
        empty = self.eq.drain_queue_once(db_path=self.qpath, handlers={})
        self.assertEqual((empty["status"], empty["pending"]), ("ok", 0))
        self.eq.enqueue("sms", {"phone": "+8801", "message": "m"},
                        db_path=self.qpath)
        pending = self.eq.drain_queue_once(
            db_path=self.qpath,
            handlers={"sms": lambda p: {
                "success": False, "status": "connection_pending",
                "message": "not connected"}})
        self.assertEqual(pending["status"], "connection_pending")
        self.assertEqual(pending["pending"], 1)
        # backoff: not due again immediately
        again = self.eq.drain_queue_once(
            db_path=self.qpath,
            handlers={"sms": lambda p: {"success": True}})
        self.assertEqual(again["processed"], 0)
        rows = self.eq.list_queue(db_path=self.qpath)
        rows[0]["next_retry_at"] = 0
        done = self.eq.process_queue(
            {"sms": lambda p: {"success": True, "status": "ok"}},
            db_path=self.qpath, now=time.time() + 7200)
        self.assertEqual(done["done"], 1)

    def test_drainer_thread_sends_and_is_idempotent(self):
        transport = FakeSmsTransport()
        self.eq.enqueue("sms", {"phone": "+8801712345678",
                                "message": "hello"}, db_path=self.qpath)
        with clean_env(**SMS_ENV):
            started = self.eq.start_queue_drainer(
                interval_seconds=10, db_path=self.qpath,
                transport=transport)
            self.assertEqual(started["status"], "started")
            again = self.eq.start_queue_drainer(
                interval_seconds=10, db_path=self.qpath,
                transport=transport)
            self.assertEqual(again["status"], "already_running")
            deadline = time.time() + 10
            while time.time() < deadline:
                if self.eq.queue_counts(db_path=self.qpath).get("done"):
                    break
                time.sleep(0.1)
        self.assertEqual(self.eq.queue_counts(db_path=self.qpath),
                         {"done": 1})
        self.assertEqual(len(transport.calls), 1)
        self.eq.stop_queue_drainer()
        with clean_env(EXTERNAL_QUEUE_DRAINER="0"):
            disabled = self.eq.start_queue_drainer(db_path=self.qpath)
        self.assertEqual(disabled["status"], "disabled")


class TestLegacySmsRepoint(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.qpath = str(Path(self._tmp.name) / "q.db")

    def test_unconfigured_honest_pending_signatures(self):
        from sms_module.sms_notifier import SMSNotifier, get_sms_notifier
        from sms_module.sms_provider import SMSProvider
        from sms_module.sms_scheduler import schedule_sms
        with clean_env():
            notifier = SMSNotifier()
            self.assertIsNone(notifier.current_provider)
            self.assertEqual(
                notifier.send_sms("01712345678", "hi")["status"],
                "connection_pending")
            self.assertIs(get_sms_notifier().__class__, SMSNotifier)
            provider = SMSProvider()
            self.assertFalse(provider.enabled)
            self.assertEqual(
                provider.send_sms("01712345678", "hi")["status"],
                "connection_pending")
            self.assertEqual(
                schedule_sms("01712345678", "hi", "2030-01-01 10:00",
                             queue_db_path=self.qpath)["status"],
                "connection_pending")

    def test_configured_sends_through_real_client(self):
        from sms_module.sms_notifier import SMSNotifier
        from sms_module.sms_provider import SMSProvider
        transport = FakeSmsTransport()
        with clean_env(**SMS_ENV):
            result = SMSNotifier(transport=transport).send_sms(
                "01712345678", "hello")
            self.assertTrue(result["success"], result)
            self.assertEqual(transport.calls[0][2]["to"],
                             "+8801712345678")
            provider = SMSProvider(transport=transport)
            self.assertTrue(provider.enabled)
            self.assertTrue(provider.send_sms(
                "01712345678", "again")["success"])
        self.assertEqual(len(transport.calls), 2)

    def test_schedule_queues_until_due_then_drains(self):
        from notification_module import external_queue
        from sms_module.sms_scheduler import schedule_sms
        transport = FakeSmsTransport()
        future = time.time() + 3600
        with clean_env(**SMS_ENV):
            result = schedule_sms("01712345678", "later", future,
                                  queue_db_path=self.qpath)
            self.assertEqual(result["status"], "queued")
            early = external_queue.drain_queue_once(
                db_path=self.qpath, transport=transport)
            self.assertEqual(early["processed"], 0)  # not due yet
            self.assertEqual(transport.calls, [])
            done = external_queue.process_queue(
                external_queue.default_handlers(transport=transport),
                db_path=self.qpath, now=future + 1)
            self.assertEqual(done["done"], 1)
            self.assertEqual(
                schedule_sms("123", "x", future,
                             queue_db_path=self.qpath)["status"],
                "invalid")
            self.assertEqual(
                schedule_sms("01712345678", "x", "not-a-time",
                             queue_db_path=self.qpath)["status"],
                "invalid")


if __name__ == "__main__":
    unittest.main()
