"""Stripe Payment Integration"""
import settings

class StripePayment:
    def __init__(self):
        self.enabled = settings.STRIPE_ENABLED
    
    def create_payment_intent(self, amount, currency='usd'):
        if not self.enabled:
            return {'success': False, 'message': 'Stripe payment disabled'}
        
        return {
            'success': True,
            'client_secret': 'pi_test_secret',
            'status': 'requires_payment_method'
        }
    
    def confirm_payment(self, payment_intent_id):
        return {'success': True, 'status': 'succeeded'}
