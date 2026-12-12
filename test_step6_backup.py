"""Step 6 backup/restore tests: real local backup, verified restore,
corrupt-backup refusal, honest status, retention, daily scheduler.

Run: ENVIRONMENT=development python -m unittest test_step6_backup -v

The DB round-trip runs in a subprocess against a temp DATABASE_PATH and
temp DATABASE_BACKUP_PATH (same isolation pattern as test_step4_auth), so
it never touches the real shop database. Pure checks (integrity,
scheduler due-logic, non-blocking thread) run in-process with temp dirs.
"""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

os.environ.setdefault('ENVIRONMENT', 'development')
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def _make_db(path, marker='Step6'):
    conn = sqlite3.connect(str(path))
    try:
        conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, name TEXT)")
        conn.execute("INSERT INTO t (name) VALUES (?)", (marker,))
        conn.commit()
    finally:
        conn.close()
    return path


class TestVerifyBackup(unittest.TestCase):
    def test_valid_backup_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = _make_db(Path(tmp) / 'good.db')
            from backup_module.integrity import verify_backup
            result = verify_backup(db)
            self.assertTrue(result['valid'], result)
            self.assertEqual(result['integrity'], 'ok')
            self.assertGreater(result['size_bytes'], 0)

    def test_garbage_empty_truncated_missing_fail(self):
        from backup_module.integrity import verify_backup
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            garbage = tmp / 'garbage.db'
            garbage.write_bytes(b'NOT A DATABASE' * 100)
            self.assertFalse(verify_backup(garbage)['valid'])
            self.assertIn('reason', verify_backup(garbage))
            empty = tmp / 'empty.db'
            empty.write_bytes(b'')
            self.assertFalse(verify_backup(empty)['valid'])
            truncated = tmp / 'truncated.db'
            truncated.write_bytes(b'SQLite format 3\x00' + b'\x00' * 10)
            self.assertFalse(verify_backup(truncated)['valid'])
            self.assertFalse(verify_backup(tmp / 'missing.db')['valid'])

    def test_copy_database_preserves_data(self):
        from backup_module.integrity import copy_database, verify_backup
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = _make_db(tmp / 'src.db', marker='CopyMe')
            dest = tmp / 'dest.db'
            copy_database(src, dest)
            self.assertTrue(verify_backup(dest)['valid'])
            conn = sqlite3.connect(str(dest))
            try:
                row = conn.execute("SELECT name FROM t").fetchone()
            finally:
                conn.close()
            self.assertEqual(row[0], 'CopyMe')


class TestSchedulerDueLogic(unittest.TestCase):
    def test_never_backed_up_is_due(self):
        from backup_module.scheduler import should_run_now
        self.assertTrue(should_run_now(None, now=datetime(2026, 12, 11, 9, 0)))

    def test_recent_success_before_today_time_is_not_due(self):
        from backup_module.scheduler import should_run_now
        now = datetime(2026, 12, 11, 9, 0)
        # Backed up 01:00 today, daily time 02:00 has passed but the
        # backup is only 8h old and predates... actually 01:00 < 02:00
        # and now (09:00) >= 02:00, so it IS due. Use 03:00 instead.
        self.assertFalse(should_run_now(datetime(2026, 12, 11, 3, 0),
                                        now=now, daily_time='02:00'))

    def test_success_before_today_scheduled_time_is_due(self):
        from backup_module.scheduler import should_run_now
        now = datetime(2026, 12, 11, 9, 0)
        self.assertTrue(should_run_now(datetime(2026, 12, 11, 1, 0),
                                       now=now, daily_time='02:00'))

    def test_success_older_than_24h_is_due(self):
        from backup_module.scheduler import should_run_now
        now = datetime(2026, 12, 11, 9, 0)
        self.assertTrue(should_run_now(now - timedelta(hours=25),
                                       now=now, daily_time='02:00'))

    def test_unparseable_history_is_due_not_skipped(self):
        from backup_module.scheduler import should_run_now
        self.assertTrue(should_run_now('not-a-date',
                                       now=datetime(2026, 12, 11, 9, 0)))

    def test_next_daily_run(self):
        from backup_module.scheduler import next_daily_run
        self.assertEqual(next_daily_run(datetime(2026, 12, 11, 1, 0), '02:00'),
                         datetime(2026, 12, 11, 2, 0))
        self.assertEqual(next_daily_run(datetime(2026, 12, 11, 3, 0), '02:00'),
                         datetime(2026, 12, 12, 2, 0))

    def test_parse_daily_time_rejects_bad_values(self):
        from backup_module.scheduler import parse_daily_time
        for bad in ('25:00', '02:60', 'nope', '2', ''):
            with self.assertRaises(ValueError, msg=bad):
                parse_daily_time(bad)

    def test_schedule_backup_reports_real_status_not_pending(self):
        from backup_module.scheduler import schedule_backup
        result = schedule_backup()
        self.assertIsInstance(result, dict)
        self.assertTrue(result.get('success'), result)
        self.assertIn(result.get('status'),
                      ('scheduler_ready', 'scheduler_disabled'))
        self.assertIn('next_backup_at', result)
        datetime.strptime(result['next_backup_at'], '%Y-%m-%d %H:%M:%S')


class _FakeDb:
    """Minimal stand-in for DatabaseManager: records log inserts, reports
    no log rows, so status is driven by files on disk."""

    def __init__(self):
        self.inserts = []

    def execute(self, query, params=None):
        self.inserts.append((query, params))
        return 1

    def fetch_all(self, query, params=None):
        return []


class TestSchedulerThreadNonBlocking(unittest.TestCase):
    def test_daemon_thread_backs_up_and_stops(self):
        import time
        from backup_module.backup import BackupManager
        from backup_module.scheduler import BackupScheduler
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src = _make_db(tmp / 'shop.db', marker='ThreadTest')
            backup_dir = tmp / 'backups'
            manager = BackupManager(db_path=src, backup_dir=backup_dir,
                                    db_manager=_FakeDb())
            scheduler = BackupScheduler(manager=manager, daily_time='02:00',
                                        check_interval_seconds=0.05)
            self.assertFalse(scheduler.running)
            scheduler.start()
            try:
                self.assertTrue(scheduler.running)
                deadline = time.time() + 5
                while time.time() < deadline:
                    if list(backup_dir.glob('backup_*.db')):
                        break
                    time.sleep(0.05)
                backups = list(backup_dir.glob('backup_*.db'))
                self.assertEqual(len(backups), 1, [b.name for b in backups])
                # A second due-check right after success must not re-run.
                second = scheduler.run_once_if_due()
                self.assertFalse(second['ran'], second)
                self.assertTrue(scheduler.status()['running'])
            finally:
                scheduler.stop()
            self.assertFalse(scheduler.running)


WORKER = r'''
import os
import shutil
import sqlite3
import time
from pathlib import Path

from backup_module.auto_backup import run_auto_backup, run_daily_backup_if_due
from backup_module.backup import BackupManager
from backup_module.integrity import verify_backup
from backup_module.restore import restore_backup
from db import get_db

db = get_db()
db.execute("INSERT INTO products (barcode, name, sale_price, stock_quantity)"
           " VALUES (?, ?, ?, ?)",
           ("STEP6-001", "Step6Widget", 150.0, 7))
db.execute("INSERT INTO customers (name, phone) VALUES (?, ?)",
           ("Step6 Customer", "01760000006"))
manager = BackupManager()

# --- honest status before any backup ---------------------------------------
status = manager.get_status()
assert status["status"] == "never_backed_up", status
assert status["last_backup_at"] is None, status
print("MARK status_never")

# --- manual backup: real, verified file --------------------------------------
result = manager.create_backup(kind="manual")
assert result["success"], result
backup_file = Path(result["backup_file"])
assert backup_file.exists() and backup_file.stat().st_size > 0, result
check = verify_backup(backup_file)
assert check["valid"] and check["integrity"] == "ok", check
assert backup_file.read_bytes()[:16] == b"SQLite format 3\x00"
print("MARK backup_ok")

status = manager.get_status()
assert status["status"] == "ok", status
assert status["last_backup_at"], status
assert status["backup_count"] >= 1, status
print("MARK status_ok")

# --- auto backup + due check ---------------------------------------------------
auto = run_auto_backup(manager)
assert auto["success"], auto
due = run_daily_backup_if_due(manager)
assert due["ran"] is False, due  # just backed up: not due again today
print("MARK auto_backup")

# --- modify the live DB, then restore the backup ------------------------------
db.execute("UPDATE products SET name = ? WHERE barcode = ?",
           ("CHANGED", "STEP6-001"))
db.execute("DELETE FROM customers WHERE phone = ?", ("01760000006",))
row = db.fetch_one("SELECT name FROM products WHERE barcode = ?",
                   ("STEP6-001",))
assert row["name"] == "CHANGED", row
assert db.fetch_one("SELECT id FROM customers WHERE phone = ?",
                    ("01760000006",)) is None

restored = manager.restore_backup(str(backup_file))
assert restored["success"], restored
safety = restored.get("safety_backup_file")
assert safety, restored
safety_path = Path(safety)
assert safety_path.exists(), restored
assert verify_backup(safety_path)["valid"], restored
conn = sqlite3.connect(str(safety_path))
try:
    kept = conn.execute("SELECT name FROM products"
                        " WHERE barcode = ?", ("STEP6-001",)).fetchone()
finally:
    conn.close()
assert kept and kept[0] == "CHANGED", kept  # safety copy holds pre-restore data
print("MARK safety_copy")

row = db.fetch_one("SELECT name FROM products WHERE barcode = ?",
                   ("STEP6-001",))
assert row["name"] == "Step6Widget", row  # backup data is back
assert db.fetch_one("SELECT id FROM customers WHERE phone = ?",
                    ("01760000006",)) is not None
print("MARK restore_roundtrip")

# --- corrupt backup: detected, restore refused, live data untouched --------------
corrupt = backup_file.parent / "corrupt.db"
corrupt.write_bytes(b"NOT-A-DATABASE" * 200)
check = verify_backup(corrupt)
assert not check["valid"] and check["reason"], check
refused = restore_backup(str(corrupt))
assert not refused["success"], refused
row = db.fetch_one("SELECT name FROM products WHERE barcode = ?",
                   ("STEP6-001",))
assert row["name"] == "Step6Widget", row
print("MARK corrupt_detected")

# --- failed backup is logged honestly, not as success ------------------------------
bad_dir_manager = BackupManager(backup_dir=Path(os.environ["TMP_BAD_DIR_FILE"]))
failed = bad_dir_manager.create_backup(kind="manual")
assert not failed["success"] and failed.get("message"), failed
status = manager.get_status()
assert status["status"] == "last_failed", status
assert status["last_failure_reason"], status
print("MARK status_failed")

missing = BackupManager(db_path=Path(os.environ["TMP_MISSING_DB"]))
missing_result = missing.create_backup(kind="manual")
assert not missing_result["success"], missing_result
print("MARK missing_source")

# --- retention: 40-day-old backup files are pruned on the next backup --------------
backup_dir = Path(os.environ["TMP_BACKUP_DIR"])
old_ts = time.time() - 40 * 86400
for name in ("backup_20200101_020000_000000.db",
             "backup_20200102_020000_000000.db"):
    old = backup_dir / name
    shutil.copy2(backup_file, old)
    os.utime(old, (old_ts, old_ts))
assert (backup_dir / "backup_20200101_020000_000000.db").exists()
again = manager.create_backup(kind="manual")
assert again["success"], again
assert not (backup_dir / "backup_20200101_020000_000000.db").exists()
assert not (backup_dir / "backup_20200102_020000_000000.db").exists()
assert Path(again["backup_file"]).exists()
print("MARK retention")
print("WORKER_OK")
'''


class TestBackupRoundTripTempDb(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        backup_dir = tmp / 'backups'
        backup_dir.mkdir()
        bad_file = tmp / 'not-a-dir'
        bad_file.write_bytes(b'x')
        env = dict(os.environ)
        env.update({
            'ENVIRONMENT': 'development',
            'DATABASE_PATH': str(tmp / 'step6.db'),
            'DATABASE_BACKUP_PATH': str(backup_dir),
            'TMP_BACKUP_DIR': str(backup_dir),
            'TMP_BAD_DIR_FILE': str(bad_file),
            'TMP_MISSING_DB': str(tmp / 'no-such.db'),
            'ADMIN_USERNAME': 'admin',
            'ADMIN_PASSWORD': 'owner-chosen-pass',
            'BCRYPT_ROUNDS': '4',
        })
        cls.result = subprocess.run(
            [sys.executable, '-c', WORKER], cwd=str(ROOT), env=env,
            capture_output=True, text=True, timeout=300)
        cls.output = cls.result.stdout

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _assert_marker(self, marker):
        self.assertEqual(
            self.result.returncode, 0,
            f"worker failed\nSTDOUT:\n{self.output}\nSTDERR:\n{self.result.stderr}")
        self.assertIn(f"MARK {marker}", self.output)

    def test_status_never_before_backup(self):
        self._assert_marker('status_never')

    def test_manual_backup_creates_valid_file(self):
        self._assert_marker('backup_ok')

    def test_status_ok_after_backup(self):
        self._assert_marker('status_ok')

    def test_auto_backup_and_due_skip(self):
        self._assert_marker('auto_backup')

    def test_restore_safety_copy(self):
        self._assert_marker('safety_copy')

    def test_restore_round_trip(self):
        self._assert_marker('restore_roundtrip')

    def test_corrupt_backup_detected_and_refused(self):
        self._assert_marker('corrupt_detected')

    def test_failed_backup_status_honest(self):
        self._assert_marker('status_failed')

    def test_missing_source_backup_fails(self):
        self._assert_marker('missing_source')

    def test_retention_prunes_old_backups(self):
        self._assert_marker('retention')


if __name__ == '__main__':
    unittest.main()
