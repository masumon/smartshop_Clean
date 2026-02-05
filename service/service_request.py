"""SmartShop POS - Service Management"""
from db import get_db
from utils import generate_service_no, get_current_datetime
import logging

logger = logging.getLogger(__name__)

class ServiceManager:
    def __init__(self):
        self.db = get_db()
    
    def create_service(self, customer_id, product_id, issue_description, service_charges=0, assigned_to=None):
        """Create a new service request"""
        try:
            service_no = generate_service_no()
            query = "INSERT INTO services (service_no, customer_id, product_id, issue_description, service_charges, assigned_to, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            service_id = self.db.execute(query, (service_no, customer_id, product_id, issue_description, service_charges, assigned_to, 'pending', get_current_datetime()))
            logger.info(f"Service created: {service_no}")
            return {'success': True, 'service_no': service_no, 'service_id': service_id}
        except Exception as e:
            logger.error(f"Failed to create service: {e}")
            return {'success': False, 'message': str(e)}
    
    def get_all_services(self, status=None):
        """Get all services or filtered by status"""
        query = "SELECT s.*, c.name as customer_name, p.name as product_name, u.full_name as assigned_user FROM services s LEFT JOIN customers c ON s.customer_id = c.id LEFT JOIN products p ON s.product_id = p.id LEFT JOIN users u ON s.assigned_to = u.id"
        if status:
            query += f" WHERE s.status = '{status}'"
        query += " ORDER BY s.created_at DESC"
        return self.db.fetch_all(query)
    
    def get_service(self, service_id):
        """Get specific service details"""
        query = """
            SELECT s.*, c.name as customer_name, p.name as product_name, u.full_name as assigned_user
            FROM services s
            LEFT JOIN customers c ON s.customer_id = c.id
            LEFT JOIN products p ON s.product_id = p.id
            LEFT JOIN users u ON s.assigned_to = u.id
            WHERE s.id = ?
        """
        return self.db.fetch_one(query, (service_id,))
    
    def update_service_status(self, service_id, status):
        """Update service status"""
        try:
            completed_at = get_current_datetime() if status == 'completed' else None
            self.db.execute("UPDATE services SET status = ?, completed_at = ? WHERE id = ?", (status, completed_at, service_id))
            logger.info(f"Service {service_id} status updated to {status}")
            return {'success': True}
        except Exception as e:
            logger.error(f"Failed to update service status: {e}")
            return {'success': False, 'message': str(e)}
    
    def update_service_charges(self, service_id, charges):
        """Update service charges"""
        try:
            self.db.execute("UPDATE services SET service_charges = ? WHERE id = ?", (charges, service_id))
            return {'success': True}
        except Exception as e:
            return {'success': False, 'message': str(e)}
    
    def get_pending_services(self):
        """Get pending services"""
        return self.get_all_services('pending')
    
    def get_completed_services(self):
        """Get completed services"""
        return self.get_all_services('completed')
    
    def assign_service(self, service_id, assigned_to):
        """Assign service to technician"""
        try:
            self.db.execute("UPDATE services SET assigned_to = ?, status = 'in_progress' WHERE id = ?", (assigned_to, service_id))
            return {'success': True}
        except Exception as e:
            return {'success': False, 'message': str(e)}

# Singleton instance
_service_manager = None

def get_service_manager():
    """Get ServiceManager singleton instance"""
    global _service_manager
    if _service_manager is None:
        _service_manager = ServiceManager()
    return _service_manager
