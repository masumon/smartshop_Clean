"""Notifications + Step 10 external-service core/queue.

SMS lives here (notification_module/sms_notifier.py) per the Step 10
scope; the legacy sms_module/ package now delegates to it (same
signatures, one implementation).
"""
from notification_module.email_notifier import EmailNotifier, send_email
from notification_module.notification_center import NotificationCenter
from notification_module.sms_notifier import SMSNotifier, get_sms_notifier

__all__ = ['EmailNotifier', 'send_email', 'NotificationCenter',
           'SMSNotifier', 'get_sms_notifier']
