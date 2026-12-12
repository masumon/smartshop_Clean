"""Legacy SMS scheduler -- repointed to the real Step 10 queue.

Old signature preserved: ``schedule_sms(phone, message,
scheduled_time)``. A scheduled SMS is stored in the durable external
queue with ``next_retry_at`` set to the scheduled time, and the
background queue drainer (started in ``main()``) sends it through
``notification_module.sms_notifier`` once due. Without the owner's
SMS keys it honestly returns ``connection_pending`` and queues
nothing -- never a fake "scheduled/sent".
"""
import logging
import sqlite3
import time
from datetime import datetime

from notification_module import external_queue
from notification_module.external_core import invalid_result, pending
from notification_module.sms_notifier import (
    SMSNotifier, normalize_bd_phone)

logger = logging.getLogger(__name__)


def _parse_when(scheduled_time):
    """Epoch seconds for a datetime / epoch / ISO-ish string, or None."""
    if isinstance(scheduled_time, datetime):
        return scheduled_time.timestamp()
    if isinstance(scheduled_time, (int, float)):
        return float(scheduled_time)
    text = str(scheduled_time or '').strip()
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d'):
        try:
            return datetime.strptime(text, fmt).timestamp()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return None


def schedule_sms(phone, message, scheduled_time, queue_db_path=None):
    number = normalize_bd_phone(phone)
    if not number:
        return invalid_result(f'Invalid phone number: {phone}')
    if not str(message or '').strip():
        return invalid_result('SMS message is empty')
    when = _parse_when(scheduled_time)
    if when is None:
        return invalid_result(
            f'Invalid scheduled time: {scheduled_time!r} '
            '(use YYYY-MM-DD HH:MM)')
    notifier = SMSNotifier(queue_db_path=queue_db_path)
    if not notifier.is_configured():
        return pending('SMS', notifier.missing_config())
    queue_id = external_queue.enqueue(
        'sms', {'phone': number, 'message': message},
        db_path=queue_db_path)
    # Hold the row until its scheduled time; the drainer only picks
    # up due rows, so a future SMS cannot send early.
    path = queue_db_path or str(external_queue.default_queue_path())
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            'UPDATE external_queue SET next_retry_at = ?, updated_at = ?'
            ' WHERE id = ?', (when, time.time(), queue_id))
        conn.commit()
    finally:
        conn.close()
    return {'success': False, 'status': 'queued', 'queue_id': queue_id,
            'scheduled_at': datetime.fromtimestamp(when).isoformat(),
            'message': 'SMS queued (#%d), will send at %s'
                       % (queue_id,
                          datetime.fromtimestamp(when).strftime(
                              '%Y-%m-%d %H:%M'))}
