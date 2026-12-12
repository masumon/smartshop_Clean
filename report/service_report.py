"""Service Report (real figures from the local DB).

Fix: ``get_technician_performance`` filtered on ``u.role = 'technician'``
but the users table has no ``role`` column (roles live in the roles
table via role_id), so it always failed. It now joins roles and
reports every employee who has services assigned, with their role name.
NULL sums on empty ranges are coerced to 0.
"""
from datetime import datetime

from core.money import quantize_bdt, to_decimal
from db import get_db


def _validate_range(start_date, end_date):
    try:
        start = datetime.strptime(str(start_date), "%Y-%m-%d").date()
        end = datetime.strptime(str(end_date), "%Y-%m-%d").date()
    except (ValueError, TypeError) as exc:
        raise ValueError("Dates must be YYYY-MM-DD") from exc
    if start > end:
        raise ValueError("start_date must not be after end_date")
    return start.isoformat(), end.isoformat()


def _money(value):
    return float(quantize_bdt(to_decimal(value)))


class ServiceReport:
    def __init__(self, db=None):
        self.db = db or get_db()

    def get_service_report(self, start_date, end_date):
        """Get service report for date range"""
        start_date, end_date = _validate_range(start_date, end_date)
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
        """Get service statistics (zeros on an empty range)."""
        start_date, end_date = _validate_range(start_date, end_date)
        query = """
            SELECT
                COUNT(*) as total_services,
                COUNT(CASE WHEN status = 'pending' THEN 1 END) as pending,
                COUNT(CASE WHEN status = 'in_progress' THEN 1 END) as in_progress,
                COUNT(CASE WHEN status = 'completed' THEN 1 END) as completed,
                COUNT(CASE WHEN status = 'cancelled' THEN 1 END) as cancelled,
                SUM(service_charges) as total_revenue
            FROM services
            WHERE DATE(created_at) BETWEEN ? AND ?
        """
        result = self.db.fetch_one(query, (start_date, end_date)) or {}
        return {
            'total_services': int(result.get('total_services') or 0),
            'pending': int(result.get('pending') or 0),
            'in_progress': int(result.get('in_progress') or 0),
            'completed': int(result.get('completed') or 0),
            'cancelled': int(result.get('cancelled') or 0),
            'total_revenue': _money(result.get('total_revenue')),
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
        start_date, end_date = _validate_range(start_date, end_date)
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
        """Per-employee service performance (role comes from roles table)."""
        start_date, end_date = _validate_range(start_date, end_date)
        query = """
            SELECT
                u.id, u.full_name, COALESCE(r.name, '') as role_name,
                COUNT(s.id) as total_services,
                COUNT(CASE WHEN s.status = 'completed' THEN 1 END) as completed,
                AVG(s.service_charges) as avg_charges,
                SUM(CASE WHEN s.status = 'completed' THEN s.service_charges ELSE 0 END) as completed_revenue
            FROM users u
            LEFT JOIN roles r ON u.role_id = r.id
            LEFT JOIN services s ON u.id = s.assigned_to AND DATE(s.created_at) BETWEEN ? AND ?
            GROUP BY u.id, u.full_name, r.name
            HAVING COUNT(s.id) > 0
            ORDER BY completed DESC, total_services DESC
        """
        rows = self.db.fetch_all(query, (start_date, end_date))
        return [{
            'id': r['id'],
            'full_name': r['full_name'],
            'role_name': r['role_name'],
            'total_services': int(r['total_services'] or 0),
            'completed': int(r['completed'] or 0),
            'avg_charges': _money(r['avg_charges']),
            'completed_revenue': _money(r['completed_revenue']),
        } for r in rows]


def generate_service_report(start_date, end_date):
    """Generate service report"""
    report = ServiceReport()
    return report.get_service_summary(start_date, end_date)
