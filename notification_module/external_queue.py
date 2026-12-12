"""Durable offline queue for external actions (Step 10).

When the shop is offline, safe-to-replay external actions are stored in a
local SQLite table and sent later by ``process_queue``:

  queued kinds:  'sms', 'email', 'ai_request', 'cloud_backup_upload',
                 'payment_status_check'
  NOT queued:    payment create/execute/confirm. Replaying those blindly
                 could double-charge a customer, so they report
                 ``status='unknown'`` on network failure and must be
                 verified with the provider first (see payment_gateway).

Guarantees:
  * Payloads never contain secrets/API keys -- handlers re-read config
    from the environment at send time.
  * ``idempotency_key`` is UNIQUE: enqueueing the same action twice
    returns the existing row instead of duplicating the send.
  * Failures retry with exponential backoff (1m, 2m, 4m, ... capped 1h)
    and stop after ``MAX_ATTEMPTS`` as ``failed`` -- visible, never
    silently dropped, never reported as sent.
  * A row is marked ``done`` only after the handler returns a result
    with ``success=True`` (i.e. the provider confirmed).

Queue file: ``EXTERNAL_QUEUE_PATH`` env, else ``database/external_queue.db``
next to the app. Tests pass an explicit ``db_path``.
"""
import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from pathlib import Path

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 8
_BASE_DELAY = 60          # seconds
_MAX_DELAY = 3600         # seconds

_SCHEMA = """
CREATE TABLE IF NOT EXISTS external_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'queued',
    attempts INTEGER NOT NULL DEFAULT 0,
    next_retry_at REAL NOT NULL DEFAULT 0,
    last_error TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_external_queue_due
    ON external_queue(status, next_retry_at);
"""


def default_queue_path():
    override = os.getenv('EXTERNAL_QUEUE_PATH', '').strip()
    if override:
        return Path(override)
    return Path(__file__).resolve().parent.parent / 'database' / 'external_queue.db'


def _connect(db_path=None):
    path = Path(db_path) if db_path else default_queue_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


def enqueue(kind, payload, idempotency_key=None, db_path=None):
    """Store an action for later sending. Returns the queue row id.

    Re-enqueueing with the same idempotency_key returns the existing id
    (no duplicate send). Payload must be JSON-serialisable and secret-free.
    """
    key = idempotency_key or f'{kind}:{uuid.uuid4().hex}'
    now = time.time()
    conn = _connect(db_path)
    try:
        conn.execute(
            'INSERT OR IGNORE INTO external_queue '
            '(kind, payload_json, idempotency_key, status, attempts, '
            ' next_retry_at, created_at, updated_at) '
            'VALUES (?, ?, ?, ?, 0, ?, ?, ?)',
            (kind, json.dumps(payload, ensure_ascii=False), key,
             'queued', now, now, now))
        conn.commit()
        row = conn.execute(
            'SELECT id FROM external_queue WHERE idempotency_key = ?',
            (key,)).fetchone()
        return int(row['id'])
    finally:
        conn.close()


def list_queue(status=None, limit=100, db_path=None):
    conn = _connect(db_path)
    try:
        if status:
            rows = conn.execute(
                'SELECT * FROM external_queue WHERE status = ? '
                'ORDER BY id LIMIT ?', (status, int(limit))).fetchall()
        else:
            rows = conn.execute(
                'SELECT * FROM external_queue ORDER BY id LIMIT ?',
                (int(limit),)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item['payload'] = json.loads(item.pop('payload_json'))
            result.append(item)
        return result
    finally:
        conn.close()


def queue_counts(db_path=None):
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            'SELECT status, COUNT(*) AS n FROM external_queue '
            'GROUP BY status').fetchall()
        return {row['status']: row['n'] for row in rows}
    finally:
        conn.close()


def _backoff_seconds(attempts):
    return min(_BASE_DELAY * (2 ** max(attempts - 1, 0)), _MAX_DELAY)


def process_queue(handlers, db_path=None, now=None, limit=50):
    """Send due queued actions through ``handlers[kind](payload) -> result``.

    A handler result with ``success=True`` marks the row done. Anything
    else (including ``connection_pending`` -- keys removed since queueing)
    schedules a retry with backoff; after MAX_ATTEMPTS the row is
    ``failed`` and stays visible for the owner. Kinds without a handler
    are left queued untouched. Returns a summary dict of real counts.
    """
    now = time.time() if now is None else now
    summary = {'processed': 0, 'done': 0, 'retry': 0, 'failed': 0,
               'skipped_no_handler': 0}
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM external_queue WHERE status = 'queued' "
            'AND next_retry_at <= ? ORDER BY id LIMIT ?',
            (now, int(limit))).fetchall()
        for row in rows:
            handler = handlers.get(row['kind'])
            if handler is None:
                summary['skipped_no_handler'] += 1
                continue
            summary['processed'] += 1
            payload = json.loads(row['payload_json'])
            try:
                result = handler(payload)
            except Exception as exc:  # handler bug must not lose the row
                result = {'success': False, 'status': 'error',
                          'message': f'handler error: {exc}'}
            attempts = row['attempts'] + 1
            if isinstance(result, dict) and result.get('success'):
                conn.execute(
                    "UPDATE external_queue SET status='done', attempts=?, "
                    'last_error=NULL, updated_at=? WHERE id=?',
                    (attempts, now, row['id']))
                summary['done'] += 1
            elif attempts >= MAX_ATTEMPTS:
                conn.execute(
                    "UPDATE external_queue SET status='failed', attempts=?, "
                    'last_error=?, updated_at=? WHERE id=?',
                    (attempts, str(result.get('message', result))[:500],
                     now, row['id']))
                summary['failed'] += 1
            else:
                conn.execute(
                    'UPDATE external_queue SET attempts=?, next_retry_at=?, '
                    'last_error=?, updated_at=? WHERE id=?',
                    (attempts, now + _backoff_seconds(attempts),
                     str(result.get('message', result))[:500],
                     now, row['id']))
                summary['retry'] += 1
            conn.commit()
        return summary
    finally:
        conn.close()


def default_handlers(transport=None, queue_db_path=None):
    """Handlers for every queued kind, built from the real clients.

    Imported lazily to avoid import cycles. ``queue_db_path`` is accepted
    for symmetry; handlers themselves never re-queue (they are the retry).
    """
    from notification_module.sms_notifier import SMSNotifier
    from notification_module.email_notifier import EmailNotifier
    from ai_module.ai_assistant import AIAssistant
    from backup_module.cloud_backup import CloudBackupUploader
    from payment_gateway.gateway_core import PaymentGateway

    sms = SMSNotifier(transport=transport)
    email = EmailNotifier()
    ai = AIAssistant(transport=transport)
    cloud = CloudBackupUploader(transport=transport)
    gateway = PaymentGateway(transport=transport)
    return {
        'sms': lambda p: sms.send_sms(p['phone'], p['message'],
                                      queue_if_offline=False),
        'email': lambda p: email.send_email(p['to'], p['subject'], p['body'],
                                            queue_if_offline=False),
        'ai_request': lambda p: ai.get_recommendation(
            p['query'], queue_if_offline=False),
        'cloud_backup_upload': lambda p: cloud.upload_backup(
            p['file_path'], object_key=p.get('object_key'),
            queue_if_offline=False),
        'payment_status_check': lambda p: gateway.verify_payment(
            p['transaction_id'], method=p.get('method')),
    }


# ---------------------------------------------------------------------------
# Startup draining (wiring): process_queue had no caller, so queued
# offline actions never sent. drain_queue_once is one explicit pass;
# start_queue_drainer runs it on a daemon thread (non-blocking, never
# raises into app startup). Honesty is unchanged: unconfigured
# providers return connection_pending, rows stay queued with backoff
# and are never reported sent; nothing here fakes a delivery.
# ---------------------------------------------------------------------------

def drain_queue_once(db_path=None, transport=None, handlers=None,
                     limit=50):
    """One draining pass with the real default handlers. Never raises.

    Returns the process_queue counts plus ``status``/``pending``:
    ``ok`` when nothing is left queued, ``connection_pending`` when
    work remains because a provider is not connected/reachable yet.
    """
    try:
        if handlers is None:
            handlers = default_handlers(transport=transport)
        summary = process_queue(handlers, db_path=db_path, limit=limit)
        counts = queue_counts(db_path=db_path)
        pending = counts.get('queued', 0)
        summary = dict(summary)
        summary['pending'] = pending
        summary['success'] = pending == 0
        summary['status'] = 'ok' if pending == 0 else 'connection_pending'
        summary['message'] = (
            'External queue drained' if pending == 0 else
            'সংযোগ বাকি / Connection pending: %d external action(s) '
            'still queued (provider not connected or offline)' % pending)
        return summary
    except Exception as exc:  # draining must never break the shop
        logger.warning('External queue drain failed (queue kept): %s', exc)
        return {'success': False, 'status': 'error',
                'message': 'External queue drain failed: %s' % exc,
                'processed': 0, 'done': 0, 'retry': 0, 'failed': 0,
                'skipped_no_handler': 0, 'pending': None}


_drainer_thread = None
_drainer_stop = threading.Event()
_drainer_lock = threading.Lock()


def _drainer_loop(interval_seconds, db_path, transport):
    while not _drainer_stop.is_set():
        drain_queue_once(db_path=db_path, transport=transport)
        _drainer_stop.wait(interval_seconds)


def start_queue_drainer(interval_seconds=None, db_path=None,
                        transport=None):
    """Start the background queue drainer once per process.

    Non-blocking (daemon thread) and never raises. Disabled with
    ``EXTERNAL_QUEUE_DRAINER=0``; interval from
    ``EXTERNAL_QUEUE_INTERVAL_SECONDS`` (default 300s, min 10s).
    Returns a status dict: started / already_running / disabled.
    """
    global _drainer_thread
    try:
        if os.getenv('EXTERNAL_QUEUE_DRAINER', '').strip() == '0':
            return {'success': False, 'status': 'disabled',
                    'message': 'External queue drainer disabled by '
                               'EXTERNAL_QUEUE_DRAINER=0'}
        if interval_seconds is None:
            try:
                interval_seconds = int(os.getenv(
                    'EXTERNAL_QUEUE_INTERVAL_SECONDS', '300'))
            except ValueError:
                interval_seconds = 300
        interval_seconds = max(10, int(interval_seconds))
        with _drainer_lock:
            if _drainer_thread is not None and _drainer_thread.is_alive():
                return {'success': True, 'status': 'already_running',
                        'message': 'External queue drainer already running'}
            _drainer_stop.clear()
            _drainer_thread = threading.Thread(
                target=_drainer_loop,
                args=(interval_seconds, db_path, transport),
                name='external-queue-drainer', daemon=True)
            _drainer_thread.start()
        return {'success': True, 'status': 'started',
                'message': 'External queue drainer started '
                           '(every %ds)' % interval_seconds}
    except Exception as exc:  # startup must never break on the drainer
        logger.warning('External queue drainer not started: %s', exc)
        return {'success': False, 'status': 'error',
                'message': 'External queue drainer not started: %s' % exc}


def stop_queue_drainer(timeout=5):
    """Stop the drainer thread (tests / clean shutdown). Never raises."""
    global _drainer_thread
    _drainer_stop.set()
    thread, _drainer_thread = _drainer_thread, None
    if thread is not None and thread.is_alive():
        thread.join(timeout=timeout)
    return {'success': True, 'status': 'stopped',
            'message': 'External queue drainer stopped'}
