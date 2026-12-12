"""Service Payment Processing (Step 5)

A payment records how much of the job's total (labour + parts) the
customer actually paid: ``services.paid_amount`` / ``payment_method`` /
``paid_at``. It never rewrites ``service_charges`` -- the price stays
the price. Columns are added by the Step 5 schema migration (db.py v7),
so this works on fresh and legacy database files.
"""
from core.money import quantize_bdt, to_db_money
from db import get_db
from utils import get_current_datetime
import logging

logger = logging.getLogger(__name__)

# Finished states, canonical + legacy names (old rows may say 'completed').
_DONE_STATES = ('done', 'completed')


class ServicePayment:
    def __init__(self, db=None):
        self.db = db if db is not None else get_db()

    def process_service_payment(self, service_id, amount,
                                payment_method='cash', notes=''):
        """Record payment for a service job (amount must be >= 0)."""
        try:
            amount_d = quantize_bdt(amount)
        except ValueError:
            return {'success': False, 'message': 'সঠিক পরিমাণ দিন'}
        if amount_d < 0:
            return {'success': False,
                    'message': 'পরিমাণ ঋণাত্মক হতে পারে না'}
        try:
            row = self.db.fetch_one(
                "SELECT id, status FROM services WHERE id = ?",
                (service_id,))
            if not row:
                return {'success': False,
                        'message': 'সার্ভিস পাওয়া যায়নি'}
            if row['status'] == 'cancelled':
                return {'success': False,
                        'message': 'বাতিল সার্ভিসে পেমেন্ট নেওয়া যায় না'}
            self.db.execute(
                "UPDATE services SET paid_amount = ?, payment_method = ?,"
                " paid_at = ? WHERE id = ?",
                (to_db_money(amount_d), payment_method,
                 get_current_datetime(), service_id))
            logger.info(f"Service {service_id} payment processed: ৳{amount_d}")
            return {'success': True,
                    'message': 'Payment processed successfully',
                    'paid_amount': float(amount_d)}
        except Exception as e:
            logger.error(f"Payment processing failed: {e}")
            return {'success': False, 'message': str(e)}

    def get_service_payment_summary(self, start_date, end_date):
        """Paid amounts in the date range (by paid_at)."""
        query = """
            SELECT
                COUNT(*) as total_transactions,
                COALESCE(SUM(paid_amount), 0) as total_collected,
                COALESCE(AVG(paid_amount), 0) as avg_charges
            FROM services
            WHERE paid_at IS NOT NULL
              AND DATE(paid_at) BETWEEN ? AND ?
        """
        result = self.db.fetch_one(query, (start_date, end_date))
        return result if result else {
            'total_transactions': 0,
            'total_collected': 0,
            'avg_charges': 0
        }

    def get_payment_by_method(self, start_date, end_date):
        """Paid-amount breakdown by method in the date range."""
        query = """
            SELECT payment_method, COUNT(*) as count,
                   COALESCE(SUM(paid_amount), 0) as total
            FROM services
            WHERE paid_at IS NOT NULL
              AND DATE(paid_at) BETWEEN ? AND ?
            GROUP BY payment_method
        """
        return self.db.fetch_all(query, (start_date, end_date))

def process_service_payment(service_id, amount, payment_method='cash'):
    """Process service payment"""
    payment = ServicePayment()
    return payment.process_service_payment(service_id, amount, payment_method)
