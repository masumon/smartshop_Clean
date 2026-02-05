"""SmartShop POS - Payment Processing"""
from db import get_db

class PaymentProcessor:
    def __init__(self):
        self.db = get_db()
    
    def process_payment(self, sale_id, amount, method="cash"):
        self.db.execute("UPDATE sales SET paid_amount = paid_amount + ?, due_amount = due_amount - ? WHERE id = ?", (amount, amount, sale_id))
        return {'success': True, 'message': 'পেমেন্ট সফল হয়েছে'}
    
    def get_payment_methods(self):
        return ['cash', 'card', 'mobile_banking', 'bank_transfer']
