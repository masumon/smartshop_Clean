"""SMS sending (Step 10) -- real client, honest when not connected.

Providers (owner supplies his own account; nothing is hard-coded):
  * ``SMS_PROVIDER=twilio`` -- Twilio REST API.
        SMS_API_KEY    = Twilio Account SID
        SMS_API_SECRET = Twilio Auth Token
        SMS_SENDER_ID  = Twilio from-number (e.g. +1...)
  * ``SMS_PROVIDER=generic`` (default when SMS_API_URL is set) -- a
    Bangladeshi SMS gateway style HTTP endpoint:
        SMS_API_URL    = gateway send URL
        SMS_API_KEY    = gateway API key (sent as Bearer token)
        SMS_SENDER_ID  = approved sender ID / mask
    Sends ``POST {sender_id, to, message}`` JSON. If the owner's gateway
    expects a different shape, that is a small mapping change here --
    the pending/queue/honesty behaviour stays the same.

Without configuration every send returns ``connection_pending``.
When configured but offline, the SMS is stored in the offline queue
(``status='queued'``) and sent by ``external_queue.process_queue`` --
it is never reported as sent before the provider confirms.
"""
import base64
import re

from notification_module.external_core import (
    ExternalNetworkError, env, http_request, invalid_result, pending,
    provider_error_detail, queued_result, error_result)
from notification_module import external_queue

_BD_PHONE = re.compile(r'^(?:\+?880|0)(1[3-9]\d{8})$')


def normalize_bd_phone(phone):
    """'01712345678' / '8801712345678' -> '+8801712345678'; None if invalid.
    Non-BD international numbers (+...) pass through unchanged."""
    text = re.sub(r'[\s\-()]', '', str(phone or ''))
    match = _BD_PHONE.match(text)
    if match:
        return '+880' + match.group(1)
    if re.match(r'^\+\d{8,15}$', text):
        return text
    return None


class SMSNotifier:
    def __init__(self, transport=None, queue_db_path=None):
        self.transport = transport or http_request
        self.queue_db_path = queue_db_path
        self.provider = env('SMS_PROVIDER', default='').lower()
        self.api_url = env('SMS_API_URL')
        self.api_key = env('SMS_API_KEY')
        self.api_secret = env('SMS_API_SECRET')
        self.sender_id = env('SMS_SENDER_ID')
        if not self.provider:
            self.provider = 'generic' if self.api_url else 'twilio'
        self.current_provider = self.provider if self.is_configured() else None

    def missing_config(self):
        if self.provider == 'twilio':
            required = [('SMS_API_KEY', self.api_key),
                        ('SMS_API_SECRET', self.api_secret),
                        ('SMS_SENDER_ID', self.sender_id)]
        else:
            required = [('SMS_API_URL', self.api_url),
                        ('SMS_API_KEY', self.api_key),
                        ('SMS_SENDER_ID', self.sender_id)]
        return [name for name, value in required if not value]

    def is_configured(self):
        return not self.missing_config()

    @property
    def enabled(self):
        return self.is_configured()

    def send_sms(self, phone, message, provider=None, queue_if_offline=True):
        number = normalize_bd_phone(phone)
        if not number:
            return invalid_result(f'Invalid phone number: {phone}')
        if not str(message or '').strip():
            return invalid_result('SMS message is empty')
        if not self.is_configured():
            return pending('SMS', self.missing_config())
        try:
            if self.provider == 'twilio':
                return self._send_twilio(number, message)
            return self._send_generic(number, message)
        except ExternalNetworkError:
            if not queue_if_offline:
                return error_result('SMS', 'network unreachable')
            queue_id = external_queue.enqueue(
                'sms', {'phone': number, 'message': message},
                db_path=self.queue_db_path)
            return queued_result('SMS', queue_id)

    def _send_twilio(self, number, message):
        url = (f'https://api.twilio.com/2010-04-01/Accounts/'
               f'{self.api_key}/Messages.json')
        auth = base64.b64encode(
            f'{self.api_key}:{self.api_secret}'.encode()).decode()
        status, body = self.transport(
            'POST', url,
            headers={'Authorization': f'Basic {auth}'},
            form_body={'From': self.sender_id, 'To': number,
                       'Body': message})
        if status in (200, 201) and isinstance(body, dict) and body.get('sid'):
            return {'success': True, 'status': 'ok', 'provider': 'twilio',
                    'message_id': body['sid'],
                    'provider_status': body.get('status'),
                    'message': 'SMS accepted by Twilio'}
        return error_result('SMS (Twilio)',
                            provider_error_detail(body), status)

    def _send_generic(self, number, message):
        status, body = self.transport(
            'POST', self.api_url,
            headers={'Authorization': f'Bearer {self.api_key}'},
            json_body={'sender_id': self.sender_id, 'to': number,
                       'message': message})
        if 200 <= status < 300:
            message_id = body.get('message_id') or body.get('id') \
                if isinstance(body, dict) else None
            return {'success': True, 'status': 'ok', 'provider': 'generic',
                    'message_id': message_id,
                    'message': 'SMS accepted by gateway'}
        return error_result('SMS gateway',
                            provider_error_detail(body), status)


_sms_notifier = None


def get_sms_notifier():
    global _sms_notifier
    if _sms_notifier is None:
        _sms_notifier = SMSNotifier()
    return _sms_notifier


def send_sms(phone, message, **kwargs):
    return SMSNotifier().send_sms(phone, message, **kwargs)
