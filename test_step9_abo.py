"""Step 9 ABO connection-layer tests (TEST mode only).

Covers: summaries-only whitelist (no personal/raw data), dedup +
supersede, delta/batched push (one call), no polling surface, kill
switch (own/env/Step-8 master), rollback (queued + sent retraction),
honest connection_pending without config / in test mode, live gate,
rate limit + daily cap, backoff/dead, volume stats, token masking.

Run: ENVIRONMENT=test /tmp/ss_venv/bin/python -m unittest test_step9_abo -v

Uses only temporary databases and a fake transport — NO real network,
never touches ABO live site/DB/settings or the real shop database.
"""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

os.environ.setdefault("ENVIRONMENT", "test")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from abo_integration import queue  # noqa: E402
from abo_integration.client import AboClient  # noqa: E402
from abo_integration.config import AboConfig  # noqa: E402
from abo_integration.engine import AboSyncEngine  # noqa: E402
from abo_integration.summaries import build_summary  # noqa: E402
from cloud_sync import kill_switch as sync_kill_switch  # noqa: E402

DAILY = {"period_date": "2026-12-11", "sales_count": 42,
         "gross_amount": "12500.5", "discount_amount": 500,
         "net_amount": "12000.50", "due_amount": "1500",
         "returns_count": 1, "returns_amount": "300"}


def _tmpdb():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    return path


class FakeTransport:
    """Records calls; configurable response. No network."""

    def __init__(self, status=200, body=None, exc=None):
        self.calls = []
        self.status, self.body, self.exc = status, body or {}, exc

    def __call__(self, method, url, payload, headers):
        self.calls.append({"method": method, "url": url,
                           "payload": payload, "headers": headers})
        if self.exc:
            raise self.exc
        return self.status, self.body


def _test_config(**kw):
    kw.setdefault("mode", "test")
    kw.setdefault("base_url", "http://localhost:9999/abo-test")
    kw.setdefault("token", "test-token-not-real")
    kw.setdefault("min_push_interval_seconds", 0)
    return AboConfig(**kw)


class AboTestCase(unittest.TestCase):
    def setUp(self):
        self.db = _tmpdb()
        self.addCleanup(lambda: os.path.exists(self.db) and os.unlink(self.db))
        self.transport = FakeTransport()
        self.now = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)
        self.engine = AboSyncEngine(
            self.db, config=_test_config(), transport=self.transport,
            clock=lambda: self.now)
        self.addCleanup(self.engine.close)

    def conn(self):
        c = sqlite3.connect(self.db)
        c.row_factory = sqlite3.Row
        self.addCleanup(c.close)
        return c


class TestSummariesOnly(AboTestCase):
    def test_valid_summary_normalised_money(self):
        payload = build_summary("daily_sales", DAILY)
        self.assertEqual(payload["gross_amount"], "12500.50")
        self.assertEqual(payload["sales_count"], 42)

    def test_personal_and_raw_fields_rejected(self):
        for bad in ("customer_name", "phone", "nid", "image", "items",
                    "invoice_no", "password"):
            data = dict(DAILY, **{bad: "x"})
            with self.assertRaises(ValueError, msg=bad):
                build_summary("daily_sales", data)

    def test_unknown_missing_and_list_rejected(self):
        with self.assertRaises(ValueError):
            build_summary("daily_sales", dict(DAILY, note="hi"))
        with self.assertRaises(ValueError):
            build_summary("daily_sales", {"period_date": "2026-12-11"})
        with self.assertRaises(ValueError):
            build_summary("nope", DAILY)
        with self.assertRaises(ValueError):
            build_summary("daily_sales", dict(DAILY, sales_count=[1, 2]))
        with self.assertRaises(ValueError):
            build_summary("daily_sales", dict(DAILY, period_date="11/12/2026"))
        with self.assertRaises(ValueError):
            build_summary("daily_sales", dict(DAILY, sales_count=1.5))

    def test_invalid_enqueue_queues_nothing(self):
        result = self.engine.enqueue_summary(
            "daily_sales", dict(DAILY, customer_name="Someone"))
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "invalid_summary")
        self.assertEqual(self.engine.status()["pending"], 0)


class TestQueueDedupDelta(AboTestCase):
    def test_dedup_same_summary_stored_once(self):
        first = self.engine.enqueue_summary("daily_sales", DAILY)
        second = self.engine.enqueue_summary("daily_sales", DAILY)
        self.assertEqual(first["status"], "queued")
        self.assertEqual(second["status"], "duplicate")
        self.assertEqual(first["idempotency_key"],
                         second["idempotency_key"])
        self.assertEqual(self.engine.status()["pending"], 1)

    def test_corrected_summary_supersedes_pending(self):
        self.engine.enqueue_summary("daily_sales", DAILY)
        corrected = dict(DAILY, net_amount="12100.00")
        self.engine.enqueue_summary("daily_sales", corrected)
        status = self.engine.status()
        self.assertEqual(status["pending"], 1)
        self.assertEqual(status["counts"]["superseded"], 1)
        due = queue.fetch_due(self.conn())
        self.assertEqual(queue.payload_of(due[0])["net_amount"], "12100.00")

    def test_delta_only_sent_not_resent(self):
        self.engine.enqueue_summary("daily_sales", DAILY)
        self.assertEqual(self.engine.push_once()["sent"], 1)
        again = self.engine.push_once()
        self.assertEqual((again["status"], again["sent"]), ("ok", 0))
        self.assertEqual(len(self.transport.calls), 1)

    def test_batched_one_call_with_per_item_keys(self):
        self.engine.enqueue_summary("daily_sales", DAILY)
        self.engine.enqueue_summary("stock_summary", {
            "period_date": "2026-12-11", "products_count": 100,
            "low_stock_count": 3, "out_of_stock_count": 1,
            "stock_value_amount": "500000"})
        result = self.engine.push_once()
        self.assertTrue(result["success"])
        self.assertEqual(result["sent"], 2)
        self.assertEqual(len(self.transport.calls), 1)  # ONE batch call
        call = self.transport.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(len(call["payload"]["items"]), 2)
        for item in call["payload"]["items"]:
            self.assertTrue(item["idempotency_key"].startswith("abo:"))
            self.assertNotIn("customer", json.dumps(item))
        self.assertEqual(call["headers"]["Idempotency-Key"],
                         call["payload"]["batch_id"])
        self.assertEqual(call["headers"]["X-ABO-Mode"], "test")

    def test_partial_acceptance_and_retry_backoff(self):
        r1 = self.engine.enqueue_summary("daily_sales", DAILY)
        self.engine.enqueue_summary("stock_summary", {
            "period_date": "2026-12-11", "products_count": 1,
            "low_stock_count": 0, "out_of_stock_count": 0,
            "stock_value_amount": "10"})
        self.transport.body = {"accepted": [r1["idempotency_key"]]}
        result = self.engine.push_once()
        self.assertEqual(result["status"], "partial")
        self.assertEqual((result["sent"], result["failed"]), (1, 1))
        status = self.engine.status()
        self.assertEqual((status["sent"], status["failed"]), (1, 1))

    def test_http_error_backoff_then_dead(self):
        self.transport.status = 500
        self.engine.enqueue_summary("daily_sales", DAILY)
        for attempt in range(queue.MAX_ATTEMPTS):
            self.now += timedelta(hours=2)  # pass backoff each time
            result = self.engine.push_once()
            self.assertFalse(result["success"])
        status = self.engine.status()
        self.assertEqual(status["dead"], 1)
        self.assertIn("500", status["last_error"])


class TestHonestPendingAndLiveGate(AboTestCase):
    def test_unconfigured_connection_pending_keeps_queue(self):
        engine = AboSyncEngine(self.db, config=AboConfig(),
                               transport=self.transport)
        self.addCleanup(engine.close)
        engine.enqueue_summary("daily_sales", DAILY)
        result = engine.push_once()
        self.assertEqual(result["status"], "connection_pending")
        self.assertFalse(result["success"])
        self.assertEqual(len(self.transport.calls), 0)  # no network
        self.assertEqual(engine.status()["pending"], 1)  # kept, not sent
        self.assertEqual(engine.status()["status"], "connection_pending")

    def test_test_mode_without_fake_transport_refuses_network(self):
        engine = AboSyncEngine(self.db, config=_test_config())  # no fake
        self.addCleanup(engine.close)
        engine.enqueue_summary("daily_sales", DAILY)
        result = engine.push_once()
        self.assertEqual(result["status"], "connection_pending")
        self.assertIn("test mode", result["message"])
        self.assertEqual(engine.status()["pending"], 1)
        self.assertEqual(engine.status()["failed"], 0)  # attempts not burnt

    def test_live_gate_requires_all_four(self):
        base = dict(mode="live", base_url="https://example.invalid/abo",
                    token="x", live_approved=True)
        self.assertTrue(AboConfig(**base).is_live_ready)
        for drop in ("mode", "base_url", "token", "live_approved"):
            cfg = dict(base)
            cfg[drop] = "test" if drop == "mode" else (
                False if drop == "live_approved" else "")
            self.assertFalse(AboConfig(**cfg).is_live_ready, drop)
            self.assertTrue(AboConfig(**cfg).missing_for_live(), drop)

    def test_http_non_localhost_and_embedded_creds_rejected(self):
        self.assertIsNotNone(AboConfig(
            base_url="http://example.com/abo", token="x").url_problem())
        self.assertIsNotNone(AboConfig(
            base_url="https://user:pass@example.com/abo",
            token="x").url_problem())
        self.assertIsNone(AboConfig(
            base_url="http://127.0.0.1:8000/abo", token="x").url_problem())

    def test_token_never_in_repr_or_status(self):
        cfg = _test_config(token="super-secret-value")
        self.assertNotIn("super-secret-value", repr(cfg))
        self.assertNotIn("super-secret-value",
                         json.dumps(cfg.status_dict()))
        engine = AboSyncEngine(self.db, config=cfg,
                               transport=self.transport)
        self.addCleanup(engine.close)
        self.assertNotIn("super-secret-value",
                         json.dumps(engine.status(), default=str))
        self.assertNotIn("super-secret-value",
                         json.dumps(engine.activation_checklist()))

    def test_activation_checklist_honest(self):
        checklist = self.engine.activation_checklist()
        self.assertFalse(checklist["ready_for_live"])
        self.assertTrue(any("LIVE_APPROVED" in m
                            for m in checklist["missing"]))

    def test_network_failure_is_connection_pending_not_fake(self):
        self.transport.exc = ConnectionError("dns failed")
        self.engine.enqueue_summary("daily_sales", DAILY)
        result = self.engine.push_once()
        self.assertEqual(result["status"], "connection_pending")
        self.assertEqual(self.engine.status()["pending"], 1)


class TestKillSwitchRollback(AboTestCase):
    def test_own_kill_switch_blocks_enqueue_and_push(self):
        self.engine.enqueue_summary("daily_sales", DAILY)
        self.engine.set_kill_switch(True)
        self.assertEqual(self.engine.push_once()["status"], "sync_disabled")
        self.assertEqual(self.engine.enqueue_summary(
            "day_end", {"period_date": "2026-12-11", "sales_count": 1,
                        "net_amount": "10", "cash_amount": "10",
                        "due_amount": "0", "expenses_amount": "0",
                        "profit_amount": "2"})["status"], "sync_disabled")
        self.assertEqual(len(self.transport.calls), 0)
        self.engine.set_kill_switch(False)
        self.assertEqual(self.engine.push_once()["sent"], 1)

    def test_env_kill_switch(self):
        self.engine.enqueue_summary("daily_sales", DAILY)
        with mock.patch.dict(os.environ, {"ABO_SYNC_KILL_SWITCH": "1"}):
            self.assertEqual(self.engine.push_once()["status"],
                             "sync_disabled")
        self.assertEqual(len(self.transport.calls), 0)

    def test_step8_master_kill_switch_stops_abo(self):
        self.engine.enqueue_summary("daily_sales", DAILY)
        sync_kill_switch.set_kill_switch(self.conn(), True)
        self.assertEqual(self.engine.push_once()["status"], "sync_disabled")
        self.assertEqual(len(self.transport.calls), 0)

    def test_rollback_queued(self):
        r = self.engine.enqueue_summary("daily_sales", DAILY)
        result = self.engine.rollback(r["idempotency_key"])
        self.assertEqual(result["status"], "rolled_back")
        self.assertEqual(self.engine.push_once()["sent"], 0)
        self.assertEqual(len(self.transport.calls), 0)
        # same content can be re-queued after rollback
        self.assertEqual(self.engine.enqueue_summary(
            "daily_sales", DAILY)["status"], "queued")

    def test_rollback_all_queued(self):
        self.engine.enqueue_summary("daily_sales", DAILY)
        result = self.engine.rollback()
        self.assertEqual(result["count"], 1)
        self.assertEqual(self.engine.status()["pending"], 0)

    def test_rollback_sent_queues_retraction(self):
        r = self.engine.enqueue_summary("daily_sales", DAILY)
        self.engine.push_once()
        result = self.engine.rollback(r["idempotency_key"],
                                      reason="wrong day total")
        self.assertEqual(result["status"], "retraction_queued")
        self.assertEqual(self.engine.status()["pending"], 1)
        self.now += timedelta(minutes=1)
        self.assertEqual(self.engine.push_once()["sent"], 1)
        item = self.transport.calls[-1]["payload"]["items"][0]
        self.assertEqual(item["kind"], "retraction")
        self.assertEqual(item["summary"]["retracts_key"],
                         r["idempotency_key"])
        # history kept: original still recorded sent
        self.assertEqual(self.engine.status()["sent"], 2)

    def test_rollback_unknown_key(self):
        self.assertEqual(self.engine.rollback("abo:nope")["status"],
                         "not_found")


class TestVolumeGuards(AboTestCase):
    def test_rate_limit_min_interval(self):
        engine = AboSyncEngine(
            self.db, config=_test_config(min_push_interval_seconds=300),
            transport=self.transport, clock=lambda: self.now)
        self.addCleanup(engine.close)
        engine.enqueue_summary("daily_sales", DAILY)
        self.assertEqual(engine.push_once()["sent"], 1)
        engine.enqueue_summary("daily_sales",
                               dict(DAILY, period_date="2026-12-12"))
        limited = engine.push_once()
        self.assertEqual(limited["status"], "rate_limited")
        self.assertEqual(len(self.transport.calls), 1)
        self.now += timedelta(seconds=301)
        self.assertEqual(engine.push_once()["sent"], 1)

    def test_daily_cap_auto_stop(self):
        engine = AboSyncEngine(
            self.db, config=_test_config(daily_byte_cap=1024),
            transport=self.transport, clock=lambda: self.now)
        self.addCleanup(engine.close)
        # seed today's usage at the cap via a first push + manual top-up
        engine.enqueue_summary("daily_sales", DAILY)
        engine.push_once()
        conn = engine._connect()
        queue.set_control(conn, "abo_bytes_day", "2026-12-11:999999")
        engine.enqueue_summary("daily_sales",
                               dict(DAILY, period_date="2026-12-12"))
        result = engine.push_once()
        self.assertEqual(result["status"], "daily_cap_reached")
        self.assertEqual(len(self.transport.calls), 1)

    def test_batch_item_cap(self):
        engine = AboSyncEngine(
            self.db, config=_test_config(max_batch_items=1),
            transport=self.transport, clock=lambda: self.now)
        self.addCleanup(engine.close)
        engine.enqueue_summary("daily_sales", DAILY)
        engine.enqueue_summary("daily_sales",
                               dict(DAILY, period_date="2026-12-12"))
        self.assertEqual(engine.push_once()["sent"], 1)
        self.assertEqual(engine.status()["pending"], 1)

    def test_volume_stats_visible(self):
        self.engine.enqueue_summary("daily_sales", DAILY)
        result = self.engine.push_once()
        self.assertGreater(result["bytes_gzip"], 0)
        stats = self.engine.status()["stats"]
        self.assertEqual(stats["total_sent"], 1)
        self.assertEqual(stats["total_bytes_gzip"], result["bytes_gzip"])
        self.assertIsNotNone(stats["last_push_at"])


class TestNoPollingSurface(unittest.TestCase):
    def test_client_and_engine_have_no_poll_or_get(self):
        for cls in (AboClient, AboSyncEngine):
            for name in dir(cls):
                lowered = name.lower()
                self.assertNotIn("poll", lowered, (cls, name))
                self.assertFalse(lowered.startswith("get_") and
                                 lowered not in ("get_status",),
                                 (cls, name))
        self.assertFalse(hasattr(AboClient, "get"))
        self.assertFalse(hasattr(AboSyncEngine, "start"))
        self.assertFalse(hasattr(AboSyncEngine, "run_forever"))

    def test_separate_tables_from_step8_outbox(self):
        db = _tmpdb()
        self.addCleanup(lambda: os.path.exists(db) and os.unlink(db))
        engine = AboSyncEngine(db, config=_test_config(),
                               transport=FakeTransport())
        self.addCleanup(engine.close)
        engine.enqueue_summary("daily_sales", DAILY)
        conn = sqlite3.connect(db)
        self.addCleanup(conn.close)
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertIn("abo_outbox", tables)
        self.assertIn("abo_control", tables)
        self.assertNotIn("sync_outbox", tables)  # untouched by ABO layer


if __name__ == "__main__":
    unittest.main()
