"""Email sending via real SMTP (Step 10).

Owner configuration (environment; nothing hard-coded):
    EMAIL_SMTP_HOST / SMTP_HOST          e.g. smtp.gmail.com
    EMAIL_SMTP_PORT / SMTP_PORT          default 587 (STARTTLS)
    EMAIL_USERNAME / SMTP_USER           mailbox login
    EMAIL_PASSWORD / SMTP_PASSWORD       mailbox / app password
    EMAIL_FROM_ADDRESS                   From header (default: username)
    EMAIL_SMTP_SSL=true                  implicit TLS (port 465 style)

Without host+username+password every send returns
``connection_pending``. When configured but the SMTP server is
unreachable, the email is stored in the offline queue
(``status='queued'``) -- never reported as sent before SMTP accepts it.
Authentication failures are reported as errors, not queued forever.
"""
import re
import smtplib
import ssl
from email.message import EmailMessage

from notification_module.external_core import (
    env, env_flag, error_result, invalid_result, pending, queued_result)
from notification_module import external_queue

_EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


class EmailNotifier:
    def __init__(self, smtp_factory=None, queue_db_path=None):
        # smtp_factory(host, port, timeout, use_ssl) -> SMTP-like object;
        # injectable for tests, real smtplib by default.
        self.smtp_factory = smtp_factory or _real_smtp
        self.queue_db_path = queue_db_path
        self.host = env('EMAIL_SMTP_HOST', 'SMTP_HOST')
        self.port = int(env('EMAIL_SMTP_PORT', 'SMTP_PORT', default='587'))
        self.username = env('EMAIL_USERNAME', 'SMTP_USER')
        self.password = env('EMAIL_PASSWORD', 'SMTP_PASSWORD')
        self.from_address = env('EMAIL_FROM_ADDRESS', default=self.username)
        self.use_ssl = env_flag('EMAIL_SMTP_SSL')

    def missing_config(self):
        required = [('EMAIL_SMTP_HOST', self.host),
                    ('EMAIL_USERNAME', self.username),
                    ('EMAIL_PASSWORD', self.password)]
        return [name for name, value in required if not value]

    def is_configured(self):
        return not self.missing_config()

    @property
    def enabled(self):
        return self.is_configured()

    def send_email(self, to, subject, body, queue_if_offline=True):
        recipients = [to] if isinstance(to, str) else list(to or [])
        if not recipients or any(not _EMAIL_RE.match(str(r).strip())
                                 for r in recipients):
            return invalid_result(f'Invalid email address: {to}')
        if not self.is_configured():
            return pending('Email', self.missing_config())
        message = EmailMessage()
        message['From'] = self.from_address
        message['To'] = ', '.join(recipients)
        message['Subject'] = str(subject or '')
        message.set_content(str(body or ''))
        try:
            with self.smtp_factory(self.host, self.port, timeout=20,
                                   use_ssl=self.use_ssl) as smtp:
                if not self.use_ssl:
                    smtp.starttls(context=ssl.create_default_context())
                smtp.login(self.username, self.password)
                refused = smtp.send_message(message)
        except smtplib.SMTPAuthenticationError:
            return error_result(
                'Email', 'SMTP login failed -- check EMAIL_USERNAME / '
                         'EMAIL_PASSWORD (app password?)')
        except (OSError, smtplib.SMTPException) as exc:
            if not queue_if_offline:
                return error_result('Email', f'SMTP unreachable: {exc}')
            queue_id = external_queue.enqueue(
                'email', {'to': recipients, 'subject': str(subject or ''),
                          'body': str(body or '')},
                db_path=self.queue_db_path)
            return queued_result('Email', queue_id)
        if refused:
            return error_result(
                'Email', f'recipients refused: {sorted(refused)}')
        return {'success': True, 'status': 'ok',
                'message': f'Email sent to {", ".join(recipients)}'}


def _real_smtp(host, port, timeout=20, use_ssl=False):
    if use_ssl:
        return smtplib.SMTP_SSL(host, port, timeout=timeout,
                                context=ssl.create_default_context())
    return smtplib.SMTP(host, port, timeout=timeout)


def send_email(to, subject, body, **kwargs):
    """Module-level convenience (original Step 1 signature preserved)."""
    return EmailNotifier().send_email(to, subject, body, **kwargs)
