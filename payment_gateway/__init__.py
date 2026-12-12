"""Payment gateways (Step 10): bKash, Nagad, Rocket, Stripe.

Real clients; ``connection_pending`` until the owner supplies his own
merchant keys via environment variables. See each module's docstring.
"""
from payment_gateway.bkash import bKashPayment
from payment_gateway.gateway_core import PaymentGateway, get_gateway_manager
from payment_gateway.nagad import NagadPayment
from payment_gateway.rocket import RocketPayment
from payment_gateway.stripe import StripePayment

__all__ = ['bKashPayment', 'NagadPayment', 'RocketPayment', 'StripePayment',
           'PaymentGateway', 'get_gateway_manager']
