"""Notification Center (Step 10).

In-app notifications (real, local) plus dispatch to the real external
channels. ``notify`` records the in-app entry always, and additionally
sends via SMS/email when a destination is given -- returning the honest
per-channel results (``connection_pending`` / ``queued`` / ``ok``) so the
UI never claims a message was delivered when it was not.
"""
import itertools
import time

from notification_module.email_notifier import EmailNotifier
from notification_module.sms_notifier import SMSNotifier

LEVELS = ('info', 'success', 'warning', 'error', 'urgent')


class NotificationCenter:
    def __init__(self, sms_notifier=None, email_notifier=None):
        self.notifications = []
        self._ids = itertools.count(1)
        self._sms = sms_notifier
        self._email = email_notifier

    def add_notification(self, title, message, level='info'):
        entry = {'id': next(self._ids), 'title': title, 'message': message,
                 'level': level if level in LEVELS else 'info',
                 'created_at': time.time(), 'read': False}
        self.notifications.append(entry)
        return entry

    def get_notifications(self, unread_only=False):
        if unread_only:
            return [n for n in self.notifications if not n['read']]
        return list(self.notifications)

    def unread_count(self):
        return sum(1 for n in self.notifications if not n['read'])

    def mark_read(self, notification_id=None):
        for entry in self.notifications:
            if notification_id is None or entry['id'] == notification_id:
                entry['read'] = True

    def clear_notifications(self):
        self.notifications = []

    def notify(self, title, message, level='info', sms_to=None,
               email_to=None):
        """Record in-app + optionally dispatch SMS/email.

        Returns {'success': True only if every requested external channel
        confirmed, 'status': worst channel status, 'channels': {...},
        'notification': entry}. With no external channel requested the
        in-app record itself is the success.
        """
        entry = self.add_notification(title, message, level)
        channels = {}
        if sms_to:
            sms = self._sms or SMSNotifier()
            channels['sms'] = sms.send_sms(sms_to, f'{title}: {message}')
        if email_to:
            email = self._email or EmailNotifier()
            channels['email'] = email.send_email(email_to, title, message)
        if not channels:
            return {'success': True, 'status': 'ok', 'channels': channels,
                    'notification': entry,
                    'message': 'In-app notification recorded'}
        success = all(c.get('success') for c in channels.values())
        status = 'ok' if success else next(
            c['status'] for c in channels.values() if not c.get('success'))
        return {'success': success, 'status': status, 'channels': channels,
                'notification': entry,
                'message': ('Notification delivered' if success else
                            'Notification recorded in-app; external '
                            f'delivery: {status}')}
