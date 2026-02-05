"""Payment Gateway Core"""
import settings

class PaymentGateway:
    def __init__(self):
        self.enabled = settings.PAYMENT_GATEWAY_ENABLED
    
    def process_payment(self, amount, method, customer_info):
        if not self.enabled:
            return {'success': False, 'message': 'Payment gateway disabled'}
        
        return {'success': True, 'transaction_id': 'TXN123456', 'status': 'completed'}
    
    def verify_payment(self, transaction_id):
        return {'success': True, 'status': 'verified'}


_gateway_manager = None

def get_gateway_manager():
    """পেমেন্ট গেটওয়ে ম্যানেজার পান"""
    global _gateway_manager
    if _gateway_manager is None:
        _gateway_manager = PaymentGateway()
    return _gateway_manager
