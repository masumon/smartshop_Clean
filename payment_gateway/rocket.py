"""Rocket (DBBL) payment client (Step 10).

Honest note: Dutch-Bangla Bank does not publish a self-serve public
Rocket merchant API; integration details (endpoint, auth scheme, payload
shape) are issued during merchant onboarding. This client therefore
implements a real, configurable REST integration and stays
``connection_pending`` until the owner supplies the DBBL-issued values:

    ROCKET_API_URL       merchant API base URL issued by DBBL
    ROCKET_MERCHANT_ID   merchant ID issued by DBBL
    ROCKET_API_KEY       API key/secret issued by DBBL (Bearer auth)
    ROCKET_MODE=sandbox|live   (label only; URL decides the environment)

Expected shape (adjust the two paths/fields here if DBBL's issued spec
differs -- pending/queue/honesty behaviour is unaffected):
    POST {base}/payment/create  {merchant_id, amount, currency, reference}
         -> {payment_id|transaction_id, payment_url?, status}
    GET  {base}/payment/status/{payment_id}
         -> {status: 'completed'|'success'|..., transaction_id}

Network failure on create returns ``status='unknown'`` and is never
auto-replayed; verify with verify_payment first.
"""
from notification_module.external_core import (
    ExternalNetworkError, env, error_result, http_request, invalid_result,
    pending, provider_error_detail, unknown_result, valid_amount)

_SUCCESS_STATES = {'completed', 'complete', 'success', 'successful', 'paid'}


class RocketPayment:
    def __init__(self, transport=None):
        self.transport = transport or http_request
        self.api_url = env('ROCKET_API_URL').rstrip('/')
        self.merchant_id = env('ROCKET_MERCHANT_ID')
        self.api_key = env('ROCKET_API_KEY')
        self.mode = env('ROCKET_MODE', default='sandbox').lower()

    def missing_config(self):
        required = [('ROCKET_API_URL', self.api_url),
                    ('ROCKET_MERCHANT_ID', self.merchant_id),
                    ('ROCKET_API_KEY', self.api_key)]
        return [name for name, value in required if not value]

    def is_configured(self):
        return not self.missing_config()

    @property
    def enabled(self):
        return self.is_configured()

    def _headers(self):
        return {'Authorization': f'Bearer {self.api_key}'}

    def create_payment(self, amount, reference):
        value = valid_amount(amount)
        if value is None:
            return invalid_result(f'Invalid amount: {amount}')
        if not str(reference or '').strip():
            return invalid_result('reference is required')
        if not self.is_configured():
            return pending('Rocket', self.missing_config())
        try:
            status, body = self.transport(
                'POST', f'{self.api_url}/payment/create',
                headers=self._headers(),
                json_body={'merchant_id': self.merchant_id,
                           'amount': f'{value:.2f}', 'currency': 'BDT',
                           'reference': str(reference)})
        except ExternalNetworkError as exc:
            return unknown_result('Rocket create', exc)
        if 200 <= status < 300 and isinstance(body, dict) and (
                body.get('payment_id') or body.get('transaction_id')):
            return {'success': True, 'status': 'created', 'mode': self.mode,
                    'payment_id': body.get('payment_id')
                    or body.get('transaction_id'),
                    'payment_url': body.get('payment_url'),
                    'provider_status': body.get('status'),
                    'message': 'Rocket payment created; verify after '
                               'customer pays'}
        return error_result('Rocket create',
                            provider_error_detail(body), status)

    def verify_payment(self, payment_id):
        if not self.is_configured():
            return pending('Rocket', self.missing_config())
        try:
            status, body = self.transport(
                'GET', f'{self.api_url}/payment/status/{payment_id}',
                headers=self._headers())
        except ExternalNetworkError as exc:
            return error_result('Rocket verify',
                                f'network unreachable: {exc}')
        if 200 <= status < 300 and isinstance(body, dict):
            state = str(body.get('status', '')).lower()
            completed = state in _SUCCESS_STATES
            return {'success': completed,
                    'status': 'ok' if completed else 'not_completed',
                    'mode': self.mode, 'payment_id': payment_id,
                    'provider_status': body.get('status'),
                    'amount': body.get('amount'),
                    'message': f'Rocket status: {body.get("status")}'}
        return error_result('Rocket verify',
                            provider_error_detail(body), status)
