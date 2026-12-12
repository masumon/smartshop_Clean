"""SmartShop POS - Payment Processing (Step 5).

Payments are never applied by raw UPDATE any more: every payment goes
through ``SaleManager.record_payment``, which runs in one transaction
with the payment row and the audit row, validates the amount, and can
never pay more than the sale's outstanding due. ``user_id`` is required
so the permission check (``create_sale``) always runs — a payment with
no acting user fails closed.
"""
from sale.sale import PAYMENT_METHODS, get_sale_manager
from utils import validate_amount


class PaymentProcessor:
    def __init__(self, db=None, sale_manager=None):
        # db is accepted for callers that used to pass one; the sale
        # manager owns all payment writes.
        self._db = db
        self._sale_manager = sale_manager

    @property
    def sale_manager(self):
        if self._sale_manager is None:
            self._sale_manager = get_sale_manager()
        return self._sale_manager

    def process_payment(self, sale_id, amount, method="cash", user_id=None):
        if user_id is None:
            return {'success': False,
                    'message': 'পেমেন্টের জন্য ব্যবহারকারী প্রয়োজন'}
        if method not in PAYMENT_METHODS:
            return {'success': False, 'message': 'অবৈধ পেমেন্ট মাধ্যম'}
        validation = validate_amount(amount, min_value=0)
        if validation is not True:
            return {'success': False, 'message': validation}
        return self.sale_manager.record_payment(
            sale_id, user_id, amount, method)

    def get_payment_methods(self):
        return list(PAYMENT_METHODS)
