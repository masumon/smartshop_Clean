"""bKash Tokenized Checkout client (Step 10).

Real flow per bKash merchant API:
  1. grant token   POST {base}/tokenized/checkout/token/grant
                   headers username/password, body {app_key, app_secret}
  2. create        POST {base}/tokenized/checkout/create
                   headers Authorization: <id_token>, X-APP-Key
                   -> paymentID + bkashURL (customer approves there)
  3. execute       POST {base}/tokenized/checkout/execute {paymentID}
                   (after customer approval; only then is money taken)
  4. query         POST {base}/tokenized/checkout/payment/status

Owner configuration (environment; nothing hard-coded):
    BKASH_APP_KEY, BKASH_APP_SECRET, BKASH_USERNAME, BKASH_PASSWORD
    BKASH_MODE=sandbox|live        (default sandbox)
    BKASH_API_URL                  (explicit base URL override)
    BKASH_CALLBACK_URL             (where bKash returns the customer)

Sandbox base: https://tokenized.sandbox.bka.sh/v1.2.0-beta
Live base:    https://tokenized.pay.bka.sh/v1.2.0-beta
Without the four credentials every call returns ``connection_pending``.
Network failure during create/execute returns ``status='unknown'`` and
is NEVER auto-replayed (double-charge risk) -- query the payment first.
"""
import time

from notification_module.external_core import (
    ExternalNetworkError, env, error_result, http_request, invalid_result,
    pending, provider_error_detail, unknown_result, valid_amount)

SANDBOX_BASE = 'https://tokenized.sandbox.bka.sh/v1.2.0-beta'
LIVE_BASE = 'https://tokenized.pay.bka.sh/v1.2.0-beta'


class bKashPayment:
    def __init__(self, transport=None):
        self.transport = transport or http_request
        self.app_key = env('BKASH_APP_KEY')
        self.app_secret = env('BKASH_APP_SECRET')
        self.username = env('BKASH_USERNAME')
        self.password = env('BKASH_PASSWORD')
        self.mode = env('BKASH_MODE', default='sandbox').lower()
        self.base_url = env('BKASH_API_URL', default=(
            LIVE_BASE if self.mode == 'live' else SANDBOX_BASE)).rstrip('/')
        self.callback_url = env('BKASH_CALLBACK_URL',
                                default='https://example.invalid/bkash/callback')
        self._id_token = None
        self._token_expires_at = 0

    def missing_config(self):
        required = [('BKASH_APP_KEY', self.app_key),
                    ('BKASH_APP_SECRET', self.app_secret),
                    ('BKASH_USERNAME', self.username),
                    ('BKASH_PASSWORD', self.password)]
        return [name for name, value in required if not value]

    def is_configured(self):
        return not self.missing_config()

    @property
    def enabled(self):
        return self.is_configured()

    def _grant_token(self):
        """Return (id_token, error_result). Caches until near expiry."""
        if self._id_token and time.time() < self._token_expires_at - 60:
            return self._id_token, None
        status, body = self.transport(
            'POST', f'{self.base_url}/tokenized/checkout/token/grant',
            headers={'username': self.username, 'password': self.password},
            json_body={'app_key': self.app_key,
                       'app_secret': self.app_secret})
        if status == 200 and isinstance(body, dict) and body.get('id_token'):
            self._id_token = body['id_token']
            self._token_expires_at = time.time() + int(
                body.get('expires_in') or 3600)
            return self._id_token, None
        return None, error_result('bKash token grant',
                                  provider_error_detail(body), status)

    def _call(self, path, payload):
        token, error = self._grant_token()
        if error:
            return None, error
        status, body = self.transport(
            'POST', f'{self.base_url}{path}',
            headers={'Authorization': token, 'X-APP-Key': self.app_key},
            json_body=payload)
        return (status, body), None

    def create_payment(self, amount, merchant_invoice_number,
                       payer_reference=None):
        value = valid_amount(amount)
        if value is None:
            return invalid_result(f'Invalid amount: {amount}')
        if not str(merchant_invoice_number or '').strip():
            return invalid_result('merchant_invoice_number is required')
        if not self.is_configured():
            return pending('bKash', self.missing_config())
        try:
            outcome, error = self._call('/tokenized/checkout/create', {
                'mode': '0011',
                'payerReference': payer_reference or str(merchant_invoice_number),
                'callbackURL': self.callback_url,
                'amount': f'{value:.2f}',
                'currency': 'BDT',
                'intent': 'sale',
                'merchantInvoiceNumber': str(merchant_invoice_number),
            })
        except ExternalNetworkError as exc:
            return unknown_result('bKash create', exc)
        if error:
            return error
        status, body = outcome
        if status == 200 and isinstance(body, dict) and body.get('paymentID'):
            return {'success': True, 'status': 'created', 'mode': self.mode,
                    'payment_id': body['paymentID'],
                    'bkash_url': body.get('bkashURL'),
                    'transaction_status': body.get('transactionStatus'),
                    'message': 'bKash payment created; customer must '
                               'approve at bkash_url, then execute_payment'}
        return error_result('bKash create',
                            provider_error_detail(body), status)

    def execute_payment(self, payment_id):
        if not self.is_configured():
            return pending('bKash', self.missing_config())
        try:
            outcome, error = self._call('/tokenized/checkout/execute',
                                        {'paymentID': payment_id})
        except ExternalNetworkError as exc:
            return unknown_result('bKash execute', exc)
        if error:
            return error
        status, body = outcome
        if status == 200 and isinstance(body, dict) \
                and body.get('transactionStatus') == 'Completed':
            return {'success': True, 'status': 'ok', 'mode': self.mode,
                    'payment_id': body.get('paymentID', payment_id),
                    'trx_id': body.get('trxID'),
                    'amount': body.get('amount'),
                    'customer_msisdn': body.get('customerMsisdn'),
                    'message': 'bKash payment completed'}
        return error_result('bKash execute',
                            provider_error_detail(body), status)

    def query_payment(self, payment_id):
        if not self.is_configured():
            return pending('bKash', self.missing_config())
        try:
            outcome, error = self._call(
                '/tokenized/checkout/payment/status',
                {'paymentID': payment_id})
        except ExternalNetworkError as exc:
            return error_result('bKash query', f'network unreachable: {exc}')
        if error:
            return error
        status, body = outcome
        if status == 200 and isinstance(body, dict) and body.get('paymentID'):
            completed = body.get('transactionStatus') == 'Completed'
            return {'success': completed, 'status': 'ok' if completed
                    else 'not_completed', 'mode': self.mode,
                    'payment_id': body['paymentID'],
                    'trx_id': body.get('trxID'),
                    'transaction_status': body.get('transactionStatus'),
                    'amount': body.get('amount'),
                    'message': f"bKash status: {body.get('transactionStatus')}"}
        return error_result('bKash query',
                            provider_error_detail(body), status)
