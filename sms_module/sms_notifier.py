"""Legacy SMS notifier path -- repointed to the real Step 10 client.

Kept for existing callers (``ui.ui_sms_module`` etc.) with the exact
old signatures; all sending now goes through
``notification_module.sms_notifier.SMSNotifier`` (real provider client,
honest ``connection_pending`` without the owner's keys, offline
queueing). No second SMS implementation lives here any more.
"""
import logging

from notification_module.sms_notifier import (
    SMSNotifier as _RealSMSNotifier)

logger = logging.getLogger(__name__)


class SMSNotifier(_RealSMSNotifier):
    """Old signature: ``SMSNotifier()``, ``send_sms(phone, message,
    provider=None)``, ``current_provider`` attribute. Extra kwargs
    (``transport``, ``queue_db_path``) pass through for tests."""

    def __init__(self, transport=None, queue_db_path=None):
        super().__init__(transport=transport,
                         queue_db_path=queue_db_path)


_sms_notifier = None


def get_sms_notifier():
    global _sms_notifier
    if _sms_notifier is None:
        _sms_notifier = SMSNotifier()
    return _sms_notifier
