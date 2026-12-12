"""Step 8 sync-engine tests: offline-first outbox, delta-only drain,
dedup, conflicts, backoff, kill switch, volume stats, and the guarantee
that sync can never break a sale.

Run: ENVIRONMENT=test /tmp/ss_venv/bin/python -m unittest test_step8_sync -v

Uses only temporary databases and a fake transport — NO real network,
never touches the real shop database or any live ABO/cloud endpoint.
"""
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

os.environ.setdefault("ENVIRONMENT", "test")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from cloud_sync import kill_switch, outbox  # noqa: E402
from cloud_sync.conflict_resolver import (  # noqa: E402
    merge_sale, resolve_sale, resolve_stock)
from cloud_sync.online_client import OnlineClient  # noqa: E402
from cloud_sync.sync_engine import DataSyncEngine  # noqa: E402


def _tmpdb():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    return path


def _connect(path):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


class FakeTransport:
    """Injectable transport: records calls, returns scripted results."""

    def __init__(self, fail=False, fail_status=503):
        self.calls = []
        self.fail = fail
        self.fail_status = fail_status

    def __call__(self, method, url, json_payload, headers):
        self.calls.append({"method": method, "url": url,
                           "payload": json_payload, "headers": dict(headers)})
        if self.fail:
            return self.fail_status, {"error": "boom"}
        return 200, {"ok": True}


class RaisingTransport:
    """Simulates the network being down (raises like requests would)."""

    def __init__(self):
        self.calls = []

    def __call__(self, method, url, json_payload, headers):
        self.calls.append(1)
        raise ConnectionError("network unreachable")


class OutboxTest(unittest.TestCase):
    def setUp(self):
        self.path = _tmpdb()
        self.conn = _connect(self.path)
        outbox.ensure_outbox_table(self.conn)

    def tearDown(self):
        self.conn.close()
        os.unlink(self.path)

    def test_enqueue_dedup_same_key_returns_existing_row(self):
        first = outbox.enqueue(self.conn, "SALE", "1", {"total": 100},
                               idempotency_key="k1")
        second = outbox.enqueue(self.conn, "SALE", "1", {"total": 100},
                                idempotency_key="k1")
        self.assertEqual(first["id"], second["id"])
        n = self.conn.execute("SELECT COUNT(*) c FROM sync_outbox"
                              ).fetchone()["c"]
        self.assertEqual(n, 1)

    def test_enqueue_without_key_generates_unique_keys(self):
        a = outbox.enqueue(self.conn, "SALE", "1", {"total": 1})
        b = outbox.enqueue(self.conn, "SALE", "1", {"total": 1})
        self.assertNotEqual(a["idempotency_key"], b["idempotency_key"])

    def test_fetch_due_only_pending_and_retry_due(self):
        now = datetime.now(timezone.utc)
        outbox.enqueue(self.conn, "SALE", "1", {}, idempotency_key="p1")
        outbox.enqueue(self.conn, "SALE", "2", {}, idempotency_key="p2")
        outbox.mark_sent(self.conn, "p2")
        outbox.enqueue(self.conn, "SALE", "3", {}, idempotency_key="f1")
        # Failed with retry far in the future: not due yet.
        outbox.mark_failed(self.conn, "f1", "err", backoff_seconds=3600)
        due = outbox.fetch_due(self.conn, limit=50, now=now)
        self.assertEqual([r["idempotency_key"] for r in due], ["p1"])
        # After the retry time passes, the failed row becomes due.
        later = now + timedelta(seconds=3601)
        due = outbox.fetch_due(self.conn, limit=50, now=later)
        self.assertEqual([r["idempotency_key"] for r in due], ["p1", "f1"])

    def test_mark_failed_backoff_then_dead_after_five(self):
        outbox.enqueue(self.conn, "SALE", "1", {}, idempotency_key="k")
        delays = []
        for _ in range(4):
            row = outbox.mark_failed(self.conn, "k", "err")
            self.assertEqual(row["status"], "failed")
            nxt = datetime.fromisoformat(row["next_retry_at"])
            created = datetime.fromisoformat(row["updated_at"])
            delays.append((nxt - created).total_seconds())
        # 60s, 120s, 240s, 480s exponential backoff.
        self.assertEqual(delays, [60, 120, 240, 480])
        row = outbox.mark_failed(self.conn, "k", "err")
        self.assertEqual(row["status"], "dead")
        self.assertEqual(row["attempts"], 5)
        self.assertIsNone(row["next_retry_at"])
        # Dead rows are never due again.
        self.assertEqual(outbox.fetch_due(self.conn, limit=10), [])

    def test_get_status_counts_oldest_and_last_error(self):
        outbox.enqueue(self.conn, "SALE", "1", {}, idempotency_key="a")
        outbox.enqueue(self.conn, "SALE", "2", {}, idempotency_key="b")
        outbox.mark_sent(self.conn, "b")
        outbox.enqueue(self.conn, "SALE", "3", {}, idempotency_key="c")
        outbox.mark_failed(self.conn, "c", "timeout")
        st = outbox.get_status(self.conn)
        self.assertEqual(st["counts"], {"pending": 1, "sent": 1,
                                        "failed": 1, "dead": 0})
        self.assertEqual(st["oldest_pending"]["idempotency_key"], "a")
        self.assertEqual(st["last_error"], "timeout")


class OnlineClientTest(unittest.TestCase):
    def test_post_batch_sends_idempotency_key_and_bearer(self):
        transport = FakeTransport()
        client = OnlineClient("https://online.example/api", token="tok123",
                              transport=transport)
        result = client.post_batch("/sync/batch", [
            {"idempotency_key": "k1", "entity_type": "SALE", "entity_id": "1",
             "payload_json": json.dumps({"total": 5})}])
        self.assertTrue(result["success"])
        self.assertEqual(result["sent"], ["k1"])
        call = transport.calls[0]
        self.assertEqual(call["headers"]["Idempotency-Key"], "k1")
        self.assertEqual(call["headers"]["Authorization"], "Bearer tok123")
        self.assertEqual(call["payload"]["payload"], {"total": 5})

    def test_post_batch_failure_status_never_raises(self):
        transport = FakeTransport(fail=True, fail_status=503)
        client = OnlineClient("https://online.example/api",
                              transport=transport)
        result = client.post_batch("/sync/batch", [
            {"idempotency_key": "k1", "payload_json": "{}"}])
        self.assertFalse(result["success"])
        self.assertEqual(result["failed"][0]["key"], "k1")

    def test_transport_exception_returns_connection_pending(self):
        client = OnlineClient("https://online.example/api",
                              transport=RaisingTransport())
        result = client.post_batch("/sync/batch", [
            {"idempotency_key": "k1", "payload_json": "{}"}])
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "connection_pending")

    def test_no_base_url_returns_connection_pending(self):
        client = OnlineClient("", transport=FakeTransport())
        result = client.post_batch("/sync/batch", [
            {"idempotency_key": "k1", "payload_json": "{}"}])
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "connection_pending")


class KillSwitchTest(unittest.TestCase):
    def setUp(self):
        self.path = _tmpdb()
        self.conn = _connect(self.path)

    def tearDown(self):
        self.conn.close()
        os.unlink(self.path)
        os.environ.pop("SYNC_KILL_SWITCH", None)

    def test_db_flag_blocks_and_unblocks(self):
        self.assertFalse(kill_switch.is_kill_switch_on(self.conn))
        kill_switch.set_kill_switch(self.conn, True)
        self.assertTrue(kill_switch.is_kill_switch_on(self.conn))
        kill_switch.set_kill_switch(self.conn, False)
        self.assertFalse(kill_switch.is_kill_switch_on(self.conn))

    def test_env_override_blocks_without_db(self):
        os.environ["SYNC_KILL_SWITCH"] = "1"
        self.assertTrue(kill_switch.is_kill_switch_on(None))
        self.assertTrue(kill_switch.is_kill_switch_on(self.conn))


class ConflictTest(unittest.TestCase):
    def test_duplicate_same_key_same_payload(self):
        sale = {"idempotency_key": "k1", "updated_at": "2026-12-11T00:00:00",
                "payload": {"total": 100}}
        self.assertEqual(resolve_sale(sale, dict(sale)), "duplicate")

    def test_newer_wins(self):
        old = {"idempotency_key": "k1", "updated_at": "2026-12-11T00:00:00",
               "payload": {"total": 100}}
        new = {"idempotency_key": "k1", "updated_at": "2026-12-11T01:00:00",
               "payload": {"total": 120}}
        self.assertEqual(resolve_sale(old, new), "keep_remote")
        self.assertEqual(resolve_sale(new, old), "keep_local")

    def test_older_remote_never_overwrites_paid_local_sale(self):
        local = {"idempotency_key": "k1", "status": "paid",
                 "updated_at": "2026-12-11T01:00:00",
                 "payload": {"total": 100}}
        remote = {"idempotency_key": "k1", "status": "open",
                  "updated_at": "2026-12-11T00:00:00",
                  "payload": {"total": 90}}
        self.assertEqual(resolve_sale(local, remote), "keep_local")
        # Even a newer remote copy that is NOT final cannot overwrite a
        # final local sale.
        remote_newer = dict(remote, updated_at="2026-12-11T02:00:00")
        self.assertEqual(resolve_sale(local, remote_newer), "keep_local")

    def test_same_timestamp_merges_and_merge_keeps_local_price(self):
        local = {"idempotency_key": "k1",
                 "updated_at": "2026-12-11T00:00:00",
                 "payload": {"total": 100, "note": "local",
                             "items": [{"product_id": 1, "price": 50}]}}
        remote = {"idempotency_key": "k1",
                  "updated_at": "2026-12-11T00:00:00",
                  "payload": {"total": 100, "note": "remote",
                              "items": [{"product_id": 2, "price": 30}]}} 
        self.assertEqual(resolve_sale(local, remote), "merge")
        merged = merge_sale(local, remote)
        self.assertEqual(merged["note"], "local")
        self.assertEqual(len(merged["items"]), 2)
        by_product = {i["product_id"]: i for i in merged["items"]}
        self.assertEqual(by_product[1]["price"], 50)  # local price kept
        self.assertEqual(by_product[2]["price"], 30)

    def test_stock_reconciles_by_events_not_absolute_values(self):
        local = [{"id": 1, "product_id": 7, "quantity": -2},
                 {"id": 2, "product_id": 7, "quantity": 10}]
        remote = [{"id": 2, "product_id": 7, "quantity": 10},
                  {"id": 3, "product_id": 7, "quantity": -1}]
        result = resolve_stock(local, remote)
        self.assertEqual(result["stock"], 7)  # -2 + 10 - 1, id 2 counted once
        self.assertEqual(result["method"], "events")
        self.assertEqual(result["movement_count"], 3)


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.path = _tmpdb()
        os.environ.pop("SYNC_KILL_SWITCH", None)

    def tearDown(self):
        os.unlink(self.path)
        os.environ.pop("SYNC_KILL_SWITCH", None)

    def _engine(self, transport):
        client = OnlineClient("https://online.example/api",
                              transport=transport)
        return DataSyncEngine(local_db_path=self.path, online_client=client)

    def test_batch_send_marks_sent_and_records_stats(self):
        transport = FakeTransport()
        engine = self._engine(transport)
        try:
            engine.sync_to_cloud("SALE", {"sale_id": 1, "total": 100},
                                 sync_id="SALE_1")
            engine.sync_to_cloud("SALE", {"sale_id": 2, "total": 50},
                                 sync_id="SALE_2")
            result = engine.sync_data()
            self.assertTrue(result["success"])
            self.assertEqual(result["sent"], 2)
            self.assertEqual(result["pending"], 0)
            self.assertEqual(len(transport.calls), 2)
            status = engine.get_sync_status()
            self.assertEqual(status["counts"]["sent"], 2)
            self.assertEqual(status["stats"]["total_sent"], 2)
            self.assertGreater(status["stats"]["total_bytes_approx"], 0)
            self.assertIsNotNone(status["stats"]["last_sync_at"])
        finally:
            engine.close()

    def test_transport_failure_marks_failed_with_backoff(self):
        engine = self._engine(RaisingTransport())
        try:
            engine.sync_to_cloud("SALE", {"sale_id": 1}, sync_id="SALE_1")
            result = engine.sync_data()
            self.assertFalse(result["success"])
            self.assertEqual(result["failed"], 1)
            self.assertEqual(result["pending"], 0)  # failed, not pending
            conn = _connect(self.path)
            try:
                row = conn.execute(
                    "SELECT * FROM sync_outbox").fetchone()
                self.assertEqual(row["status"], "failed")
                self.assertEqual(row["attempts"], 1)
                self.assertIsNotNone(row["next_retry_at"])
                self.assertIn("unreachable", row["last_error"])
                # Retry-after respected: not due immediately.
                self.assertEqual(outbox.fetch_due(conn, limit=10), [])
            finally:
                conn.close()
        finally:
            engine.close()

    def test_five_failures_go_dead(self):
        engine = self._engine(RaisingTransport())
        try:
            engine.sync_to_cloud("SALE", {"sale_id": 1}, sync_id="SALE_1")
            for i in range(5):
                # Force the row due again by moving next_retry_at to the past.
                conn = _connect(self.path)
                try:
                    conn.execute("UPDATE sync_outbox SET next_retry_at ="
                                 " '2000-01-01T00:00:00+00:00'")
                    conn.commit()
                finally:
                    conn.close()
                result = engine.sync_data()
                self.assertFalse(result["success"])
            status = engine.get_sync_status()
            self.assertEqual(status["counts"]["dead"], 1)
            self.assertEqual(status["counts"]["failed"], 0)
        finally:
            engine.close()

    def test_kill_switch_blocks_send_without_network(self):
        transport = FakeTransport()
        engine = self._engine(transport)
        try:
            engine.sync_to_cloud("SALE", {"sale_id": 1}, sync_id="SALE_1")
            conn = _connect(self.path)
            try:
                kill_switch.set_kill_switch(conn, True)
            finally:
                conn.close()
            result = engine.sync_data()
            self.assertFalse(result["success"])
            self.assertEqual(result["status"], "sync_disabled")
            self.assertEqual(len(transport.calls), 0)
            # Enqueue is also refused while the switch is on.
            queued = engine.sync_to_cloud("SALE", {"sale_id": 2},
                                          sync_id="SALE_2")
            self.assertEqual(queued["status"], "sync_disabled")
            # Switch off: the queued row now drains normally.
            conn = _connect(self.path)
            try:
                kill_switch.set_kill_switch(conn, False)
            finally:
                conn.close()
            result = engine.sync_data()
            self.assertTrue(result["success"])
            self.assertEqual(result["sent"], 1)
        finally:
            engine.close()

    def test_no_client_reports_connection_pending_and_keeps_queue(self):
        engine = DataSyncEngine(local_db_path=self.path, online_client=None)
        try:
            engine.sync_to_cloud("SALE", {"sale_id": 1}, sync_id="SALE_1")
            result = engine.sync_data()
            self.assertFalse(result["success"])
            self.assertEqual(result["status"], "connection_pending")
            self.assertEqual(result["pending"], 1)
        finally:
            engine.close()

    def test_sale_flow_unaffected_when_client_always_fails(self):
        """Enqueue returns 'queued' and raises nothing, even with a dead
        network — the sale itself is already saved locally."""
        engine = self._engine(RaisingTransport())
        try:
            result = engine.sync_sale_inventory(
                [{"product_id": 1, "quantity": 2}], sync_id="SALE_9")
            self.assertEqual(result["status"], "queued")
            result = engine.sync_sale_loyalty(3, 500, sync_id="SALE_9")
            self.assertEqual(result["status"], "queued")
            result = engine.sync_customer_purchase_history(3, 9,
                                                           sync_id="SALE_9")
            self.assertEqual(result["status"], "queued")
            result = engine.sync_sale_report({"total": 500},
                                             sync_id="SALE_9")
            self.assertEqual(result["status"], "queued")
            result = engine.sync_payment_transaction(
                {"sale_id": 9, "method": "cash", "amount": 500,
                 "transaction_id": "INV-9"}, sync_id="SALE_9")
            self.assertEqual(result["status"], "queued")
            result = engine.sync_low_stock_alert(1, sync_id="SALE_9")
            self.assertEqual(result["status"], "queued")
            result = engine.sync_backup_trigger("SALES_DATA", sync_id="SALE_9")
            self.assertEqual(result["status"], "queued")
            # Same sync_id + same entity dedupes: re-enqueue is idempotent.
            again = engine.sync_sale_inventory(
                [{"product_id": 1, "quantity": 2}], sync_id="SALE_9")
            self.assertEqual(again["outbox_id"],
                             engine.sync_sale_inventory(
                                 [{"product_id": 1, "quantity": 2}],
                                 sync_id="SALE_9")["outbox_id"])
            # And a failed drain still raises nothing.
            drained = engine.sync_data()
            self.assertFalse(drained["success"])
            self.assertEqual(drained["failed"], 7)
            status = engine.get_sync_status()
            self.assertEqual(status["counts"]["failed"], 7)
        finally:
            engine.close()

    def test_trigger_sync_alias_and_delta_only(self):
        transport = FakeTransport()
        engine = self._engine(transport)
        try:
            engine.sync_to_cloud("SALE", {"sale_id": 1}, sync_id="SALE_1")
            engine.sync_to_cloud("SALE", {"sale_id": 2}, sync_id="SALE_2")
            first = engine.trigger_sync()
            self.assertEqual(first["sent"], 2)
            # Second run sends nothing: already-sent rows are not re-sent.
            second = engine.sync_data()
            self.assertEqual(second["sent"], 0)
            self.assertEqual(len(transport.calls), 2)
        finally:
            engine.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
