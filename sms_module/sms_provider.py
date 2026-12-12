"""Legacy SMS provider path -- repointed to the real Step 10 client.

Old signature preserved (``SMSProvider()``, ``send_sms(phone,
message)``, ``enabled``); sending is delegated to
``notification_module.sms_notifier.SMSNotifier`` so there is exactly
one SMS implementation: honest ``connection_pending`` without the
owner's keys, offline queueing when configured but unreachable.
"""
from notification_module.sms_notifier import (
    SMSNotifier as _RealSMSNotifier)


class SMSProvider:
    def __init__(self, transport=None, queue_db_path=None):
        self._notifier = _RealSMSNotifier(
            transport=transport, queue_db_path=queue_db_path)

    @property
    def enabled(self):
        return self._notifier.is_configured()

    def send_sms(self, phone, message):
        return self._notifier.send_sms(phone, message)
