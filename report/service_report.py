"""Service Report"""
from db import get_db
from datetime import datetime

class ServiceReport:
    def __init__(self):
        self.db = get_db()
    
    def get_service_report(self, start_date, end_date):
        """Get service report for date range"""
        query = """
            SELECT s.*, c.name as customer_name, p.name as product_name, u.full_name as assigned_user
            FROM services s
            LEFT JOIN customers c ON s.customer_id = c.id
            LEFT JOIN products p ON s.product_id = p.id
            LEFT JOIN users u ON s.assigned_to = u.id
            WHERE DATE(s.created_at) BETWEEN ? AND ?
            ORDER BY s.created_at DESC
        """
        return self.db.fetch_all(query, (start_date, end_date))
    
    def get_service_summary(self, start_date, end_date):
        """Get service statistics"""
        query = """
            SELECT 
                COUNT(*) as total_services,
                COUNT(CASE WHEN status = 'pending' THEN 1 END) as pending,
                COUNT(CASE WHEN status = 'in_progress' THEN 1 END) as in_progress,
                COUNT(CASE WHEN status = 'completed' THEN 1 END) as completed,
                SUM(service_charges) as total_revenue
            FROM services
            WHERE DATE(created_at) BETWEEN ? AND ?
        """
        result = self.db.fetch_one(query, (start_date, end_date))
        return result if result else {
            'total_services': 0,
            'pending': 0,
            'in_progress': 0,
            'completed': 0,
            'total_revenue': 0
        }
    
    def get_pending_services(self):
        """Get pending services"""
        query = """
            SELECT s.*, c.name as customer_name, p.name as product_name
            FROM services s
            LEFT JOIN customers c ON s.customer_id = c.id
            LEFT JOIN products p ON s.product_id = p.id
            WHERE s.status IN ('pending', 'in_progress')
            ORDER BY s.created_at DESC
        """
        return self.db.fetch_all(query)
    
    def get_completed_services(self, start_date, end_date):
        """Get completed services"""
        query = """
            SELECT s.*, c.name as customer_name, p.name as product_name
            FROM services s
            LEFT JOIN customers c ON s.customer_id = c.id
            LEFT JOIN products p ON s.product_id = p.id
            WHERE s.status = 'completed' AND DATE(s.completed_at) BETWEEN ? AND ?
            ORDER BY s.completed_at DESC
        """
        return self.db.fetch_all(query, (start_date, end_date))
    
    def get_technician_performance(self, start_date, end_date):
        """Get technician performance"""
        query = """
            SELECT 
                u.id, u.full_name,
                COUNT(s.id) as total_services,
                COUNT(CASE WHEN s.status = 'completed' THEN 1 END) as completed,
                AVG(s.service_charges) as avg_charges
            FROM users u
            LEFT JOIN services s ON u.id = s.assigned_to AND DATE(s.created_at) BETWEEN ? AND ?
            WHERE u.role = 'technician'
            GROUP BY u.id, u.full_name
            ORDER BY completed DESC
        """
        return self.db.fetch_all(query, (start_date, end_date))

def generate_service_report(start_date, end_date):
    """Generate service report"""
    report = ServiceReport()
    return report.get_service_summary(start_date, end_date)
