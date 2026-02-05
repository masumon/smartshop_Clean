"""Service Payment Processing"""
from db import get_db
from utils import get_current_datetime
import logging

logger = logging.getLogger(__name__)

class ServicePayment:
    def __init__(self):
        self.db = get_db()
    
    def process_service_payment(self, service_id, amount, payment_method='cash', notes=''):
        """Process service payment"""
        try:
            self.db.execute(
                "UPDATE services SET service_charges = ?, payment_method = ?, paid_at = ? WHERE id = ?",
                (amount, payment_method, get_current_datetime(), service_id)
            )
            logger.info(f"Service {service_id} payment processed: ৳{amount}")
            return {'success': True, 'message': 'Payment processed successfully'}
        except Exception as e:
            logger.error(f"Payment processing failed: {e}")
            return {'success': False, 'message': str(e)}
    
    def get_service_payment_summary(self, start_date, end_date):
        """Get payment summary for date range"""
        query = """
            SELECT 
                COUNT(*) as total_transactions,
                SUM(service_charges) as total_collected,
                AVG(service_charges) as avg_charges
            FROM services
            WHERE status = 'completed' AND DATE(completed_at) BETWEEN ? AND ?
        """
        result = self.db.fetch_one(query, (start_date, end_date))
        return result if result else {
            'total_transactions': 0,
            'total_collected': 0,
            'avg_charges': 0
        }
    
    def get_payment_by_method(self, start_date, end_date):
        """Get payment breakdown by method"""
        query = """
            SELECT payment_method, COUNT(*) as count, SUM(service_charges) as total
            FROM services
            WHERE status = 'completed' AND DATE(completed_at) BETWEEN ? AND ?
            GROUP BY payment_method
        """
        return self.db.fetch_all(query, (start_date, end_date))

def process_service_payment(service_id, amount, payment_method='cash'):
    """Process service payment"""
    payment = ServicePayment()
    return payment.process_service_payment(service_id, amount, payment_method)
