"""Stripe PaymentIntents client (Step 10), stdlib only.

Real flow: create PaymentIntent -> customer confirms with card
(client_secret in a Stripe UI) -> confirm/retrieve here to verify.
Amounts are sent in the currency's minor unit (cents/paisa).

Owner configuration (environment; nothing hard-coded):
    STRIPE_API_SECRET  (or STRIPE_API_KEY)  secret key: sk_test_... for
                       test/sandbox mode, sk_live_... for live. A
                       publishable pk_ key is rejected -- it cannot
                       create intents server-side.
    STRIPE_API_URL     base override (default https://api.stripe.com)

Create uses an Idempotency-Key derived from the caller's reference so a
retried create cannot duplicate the intent. Network failure returns
``status='unknown'``; verify by retrieving the intent before retrying.
"""
import uuid

from notification_module.external_core import (
    ExternalNetworkError, env, error_result, http_request, invalid_result,
    pending, provider_error_detail, unknown_result, valid_amount)

# Currencies Stripe treats as zero-decimal (amount already in major unit).
ZERO_DECIMAL = {'bif', 'clp', 'djf', 'gnf', 'jpy', 'kmf', 'krw', 'mga',
                'pyg', 'rwf', 'ugx', 'vnd', 'vuv', 'xaf', 'xof', 'xpf'}


class StripePayment:
    def __init__(self, transport=None):
        self.transport = transport or http_request
        self.secret_key = env('STRIPE_API_SECRET', 'STRIPE_API_KEY')
        self.base_url = env('STRIPE_API_URL',
                            default='https://api.stripe.com').rstrip('/')

    def missing_config(self):
        return [] if self.secret_key else ['STRIPE_API_SECRET']

    def is_configured(self):
        return bool(self.secret_key) and self.secret_key.startswith('sk_')

    @property
    def enabled(self):
        return self.is_configured()

    @property
    def mode(self):
        return 'test' if self.secret_key.startswith('sk_test_') else 'live'

    def _call(self, method, path, form_body=None, idempotency_key=None):
        headers = {'Authorization': f'Bearer {self.secret_key}'}
        if idempotency_key:
            headers['Idempotency-Key'] = idempotency_key
        return self.transport(method, f'{self.base_url}{path}',
                              headers=headers, form_body=form_body)

    def create_payment_intent(self, amount, currency='usd', reference=None,
                              description=None):
        value = valid_amount(amount)
        if value is None:
            return invalid_result(f'Invalid amount: {amount}')
        if not self.secret_key:
            return pending('Stripe', self.missing_config())
        if not self.is_configured():
            return invalid_result(
                'STRIPE_API_SECRET must be a secret key (sk_test_/sk_live_), '
                'not a publishable key')
        currency = str(currency or 'usd').lower()
        minor = int(round(value)) if currency in ZERO_DECIMAL \
            else int(round(value * 100))
        form = {'amount': minor, 'currency': currency,
                'automatic_payment_methods[enabled]': 'true'}
        if description:
            form['description'] = description
        if reference:
            form['metadata[reference]'] = str(reference)
        idempotency = f'smartshop:{reference}' if reference \
            else f'smartshop:{uuid.uuid4().hex}'
        try:
            status, body = self._call('POST', '/v1/payment_intents', form,
                                      idempotency_key=idempotency)
        except ExternalNetworkError as exc:
            return unknown_result('Stripe create intent', exc)
        if status == 200 and isinstance(body, dict) and body.get('id'):
            return {'success': True, 'status': 'created', 'mode': self.mode,
                    'payment_intent_id': body['id'],
                    'client_secret': body.get('client_secret'),
                    'intent_status': body.get('status'),
                    'amount': value, 'currency': currency,
                    'message': 'Stripe PaymentIntent created; customer '
                               'confirms with client_secret'}
        return error_result('Stripe create intent',
                            provider_error_detail(body), status)

    def confirm_payment(self, payment_intent_id):
        if not self.secret_key:
            return pending('Stripe', self.missing_config())
        if not self.is_configured():
            return invalid_result('STRIPE_API_SECRET must be an sk_ key')
        try:
            status, body = self._call(
                'POST', f'/v1/payment_intents/{payment_intent_id}/confirm',
                form_body={})
        except ExternalNetworkError as exc:
            return unknown_result('Stripe confirm', exc)
        return self._intent_result('Stripe confirm', status, body)

    def retrieve_payment_intent(self, payment_intent_id):
        """Verify final state (also the gateway_core verify path)."""
        if not self.secret_key:
            return pending('Stripe', self.missing_config())
        if not self.is_configured():
            return invalid_result('STRIPE_API_SECRET must be an sk_ key')
        try:
            status, body = self._call(
                'GET', f'/v1/payment_intents/{payment_intent_id}')
        except ExternalNetworkError as exc:
            return error_result('Stripe retrieve',
                                f'network unreachable: {exc}')
        return self._intent_result('Stripe retrieve', status, body)

    def _intent_result(self, label, status, body):
        if status == 200 and isinstance(body, dict) and body.get('id'):
            succeeded = body.get('status') == 'succeeded'
            return {'success': succeeded,
                    'status': 'ok' if succeeded else 'not_completed',
                    'mode': self.mode, 'payment_intent_id': body['id'],
                    'intent_status': body.get('status'),
                    'amount_received': body.get('amount_received'),
                    'currency': body.get('currency'),
                    'message': f"Stripe intent status: {body.get('status')}"}
        return error_result(label, provider_error_detail(body), status)
