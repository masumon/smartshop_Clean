"""সার্ভিস ম্যানেজমেন্ট মডিউল"""
from db import get_db


class ServiceManager:
    """সার্ভিস অনুরোধ ম্যানেজমেন্ট"""
    
    def __init__(self):
        self.db = get_db()
    
    def create_service_request(self, customer_id, product_id, issue_description, priority="medium"):
        """নতুন সার্ভিস অনুরোধ তৈরি করুন"""
        try:
            query = """
                INSERT INTO service_requests (customer_id, product_id, issue_description, priority, status, created_at)
                VALUES (?, ?, ?, ?, ?, datetime('now'))
            """
            result = self.db.execute(query, (customer_id, product_id, issue_description, priority, 'pending'))
            return {"success": True, "request_id": result}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def get_all_service_requests(self):
        """সমস্ত সার্ভিস অনুরোধ পান"""
        try:
            query = """
                SELECT sr.*, c.name as customer_name, p.name as product_name
                FROM service_requests sr
                LEFT JOIN customers c ON sr.customer_id = c.id
                LEFT JOIN products p ON sr.product_id = p.id
                ORDER BY sr.created_at DESC
            """
            return self.db.fetch_all(query)
        except Exception as e:
            return []
    
    def get_pending_requests(self):
        """অপেক্ষমাণ সার্ভিস অনুরোধ পান"""
        try:
            query = """
                SELECT sr.*, c.name as customer_name, p.name as product_name
                FROM service_requests sr
                LEFT JOIN customers c ON sr.customer_id = c.id
                LEFT JOIN products p ON sr.product_id = p.id
                WHERE sr.status = 'pending'
                ORDER BY sr.priority DESC, sr.created_at ASC
            """
            return self.db.fetch_all(query)
        except Exception as e:
            return []
    
    def update_service_status(self, request_id, status, notes=""):
        """সার্ভিস অবস্থা আপডেট করুন"""
        try:
            query = """
                UPDATE service_requests 
                SET status = ?, notes = ?, updated_at = datetime('now')
                WHERE id = ?
            """
            self.db.execute(query, (status, notes, request_id))
            return {"success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def close_service_request(self, request_id, resolution):
        """সার্ভিস অনুরোধ বন্ধ করুন"""
        try:
            query = """
                UPDATE service_requests 
                SET status = 'completed', resolution = ?, closed_at = datetime('now')
                WHERE id = ?
            """
            self.db.execute(query, (resolution, request_id))
            return {"success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}


_service_manager = None

def get_service_manager():
    """সার্ভিস ম্যানেজার পান"""
    global _service_manager
    if _service_manager is None:
        _service_manager = ServiceManager()
    return _service_manager
