"""Payment Gateway Core (Step 10): one entry point over bKash / Nagad /
Rocket / Stripe.

``process_payment`` creates a payment on the chosen gateway (customer
then approves on the gateway page / with card); ``verify_payment``
checks the final state. A gateway without the owner's keys returns
``connection_pending`` -- never a fake success. ``gateway_status()``
reports each gateway's real configured/mode state for the settings UI
(no secret values, only missing env-var names).

Offline behaviour: create is never queued/replayed (double-charge
risk); a *status check* may be queued via
``queue_status_check`` and drained by the external queue.
"""
from notification_module.external_core import invalid_result, pending
from notification_module import external_queue
from payment_gateway.bkash import bKashPayment
from payment_gateway.nagad import NagadPayment
from payment_gateway.rocket import RocketPayment
from payment_gateway.stripe import StripePayment

METHODS = ('bkash', 'nagad', 'rocket', 'stripe')


class PaymentGateway:
    def __init__(self, transport=None, queue_db_path=None):
        self.transport = transport
        self.queue_db_path = queue_db_path
        self._clients = {
            'bkash': bKashPayment(transport=transport),
            'nagad': NagadPayment(transport=transport),
            'rocket': RocketPayment(transport=transport),
            'stripe': StripePayment(transport=transport),
        }

    @property
    def enabled(self):
        return any(client.is_configured()
                   for client in self._clients.values())

    def gateway_status(self):
        """Per-gateway {configured, mode, missing} -- safe to display."""
        return {name: {'configured': client.is_configured(),
                       'mode': getattr(client, 'mode', None),
                       'missing': client.missing_config()}
                for name, client in self._clients.items()}

    def _client(self, method):
        return self._clients.get(str(method or '').lower())

    def process_payment(self, amount, method, customer_info=None,
                        reference=None):
        """Create a payment. ``reference`` defaults to the invoice/order
        id in customer_info (invoice_no / order_id / reference)."""
        client = self._client(method)
        if client is None:
            return invalid_result(
                f'Unknown payment method: {method} '
                f'(use one of {", ".join(METHODS)})')
        info = customer_info or {}
        reference = reference or info.get('reference') \
            or info.get('invoice_no') or info.get('order_id')
        name = str(method).lower()
        if name == 'bkash':
            result = client.create_payment(
                amount, reference or 'INV-UNKNOWN',
                payer_reference=info.get('phone'))
        elif name == 'nagad':
            result = client.create_payment(amount,
                                           reference or 'ORD-UNKNOWN')
        elif name == 'rocket':
            result = client.create_payment(amount,
                                           reference or 'REF-UNKNOWN')
        else:  # stripe
            result = client.create_payment_intent(
                amount, currency=info.get('currency', 'usd'),
                reference=reference)
        result.setdefault('method', name)
        return result

    def verify_payment(self, transaction_id, method=None):
        """Verify final state. ``method`` should be given; without it we
        can only guess Stripe intent ids (pi_...) -- anything else is an
        honest 'invalid' rather than querying the wrong gateway."""
        name = str(method or '').lower()
        if not name and str(transaction_id).startswith('pi_'):
            name = 'stripe'
        client = self._client(name)
        if client is None:
            if not self.enabled:
                return pending('Payment gateway')
            return invalid_result(
                'verify_payment needs method= one of '
                + ', '.join(METHODS))
        if name == 'bkash':
            result = client.query_payment(transaction_id)
        elif name == 'stripe':
            result = client.retrieve_payment_intent(transaction_id)
        else:
            result = client.verify_payment(transaction_id)
        result.setdefault('method', name)
        return result

    def queue_status_check(self, transaction_id, method):
        """Queue a status re-check for when the shop is back online.
        Safe to replay: it only reads provider state."""
        if str(method or '').lower() not in METHODS:
            return invalid_result(f'Unknown payment method: {method}')
        queue_id = external_queue.enqueue(
            'payment_status_check',
            {'transaction_id': str(transaction_id),
             'method': str(method).lower()},
            idempotency_key=f'payment_status_check:{method}:{transaction_id}',
            db_path=self.queue_db_path)
        return {'success': False, 'status': 'queued', 'queue_id': queue_id,
                'message': 'Payment status check queued for when online'}


_gateway_manager = None


def get_gateway_manager():
    global _gateway_manager
    if _gateway_manager is None:
        _gateway_manager = PaymentGateway()
    return _gateway_manager
