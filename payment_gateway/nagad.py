"""Nagad Payment Integration"""
import settings

class NagadPayment:
    def __init__(self):
        self.merchant_id = settings.NAGAD_MERCHANT_ID
        self.enabled = settings.NAGAD_ENABLED
    
    def create_payment(self, amount, order_id):
        if not self.enabled:
            return {'success': False, 'message': 'Nagad payment disabled'}
        
        return {
            'success': True,
            'payment_id': 'NAGAD-' + order_id,
            'status': 'pending'
        }
    
    def verify_payment(self, payment_id):
        return {'success': True, 'status': 'completed'}
