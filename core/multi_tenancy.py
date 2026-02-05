"""
SmartShop POS - Multi-tenancy Support
একাধিক ব্যবসা/টেনেন্ট সাপোর্ট করার জন্য আর্কিটেকচার
"""
import logging
from typing import Dict, Optional, Any
from functools import wraps
from flask import request, g, jsonify
from db import get_db

logger = logging.getLogger(__name__)


class Tenant:
    """একটি টেনেন্ট (ব্যবসা) represent করে"""

    def __init__(self, tenant_id: int, name: str, domain: str, status: str = "active"):
        """
        Tenant তৈরি করুন

        Args:
            tenant_id: Tenant unique ID
            name: ব্যবসার নাম
            domain: ব্যবসার ডোমেইন (e.g., shop1.smartshop.local)
            status: Tenant স্ট্যাটাস (active/inactive/suspended)
        """
        self.tenant_id = tenant_id
        self.name = name
        self.domain = domain
        self.status = status
        self.settings: Dict[str, Any] = {}

    def is_active(self) -> bool:
        """Tenant active কিনা check করুন"""
        return self.status == "active"

    def to_dict(self) -> Dict:
        """Tenant info dict এ convert করুন"""
        return {
            'tenant_id': self.tenant_id,
            'name': self.name,
            'domain': self.domain,
            'status': self.status
        }


class TenantManager:
    """সব টেনেন্ট manage করে"""

    def __init__(self):
        self.db = get_db()
        self._tenants_cache: Dict[int, Tenant] = {}

    def get_tenant_by_id(self, tenant_id: int) -> Optional[Tenant]:
        """ID দিয়ে টেনেন্ট পান"""
        # Cache থেকে প্রথমে চেক করুন
        if tenant_id in self._tenants_cache:
            return self._tenants_cache[tenant_id]

        try:
            query = "SELECT id, name, domain, status FROM tenants WHERE id = ?"
            result = self.db.fetch_one(query, (tenant_id,))

            if not result:
                return None

            tenant = Tenant(
                result['id'],
                result['name'],
                result['domain'],
                result['status']
            )

            # Cache এ রাখুন
            self._tenants_cache[tenant_id] = tenant
            return tenant

        except Exception as e:
            logger.error(f"Error getting tenant by ID: {e}")
            return None

    def get_tenant_by_domain(self, domain: str) -> Optional[Tenant]:
        """ডোমেইন দিয়ে টেনেন্ট পান"""
        try:
            query = "SELECT id, name, domain, status FROM tenants WHERE domain = ?"
            result = self.db.fetch_one(query, (domain,))

            if not result:
                return None

            tenant = Tenant(
                result['id'],
                result['name'],
                result['domain'],
                result['status']
            )

            # Cache এ রাখুন
            self._tenants_cache[tenant.tenant_id] = tenant
            return tenant

        except Exception as e:
            logger.error(f"Error getting tenant by domain: {e}")
            return None

    def create_tenant(self, name: str, domain: str) -> Optional[Tenant]:
        """নতুন টেনেন্ট তৈরি করুন"""
        try:
            query = """
                INSERT INTO tenants (name, domain, status)
                VALUES (?, ?, 'active')
            """
            tenant_id = self.db.execute(query, (name, domain))

            tenant = Tenant(tenant_id, name, domain, "active")
            self._tenants_cache[tenant_id] = tenant

            logger.info(f"Tenant created: {name} ({domain})")
            return tenant

        except Exception as e:
            logger.error(f"Error creating tenant: {e}")
            return None

    def list_tenants(self, active_only: bool = True) -> list:
        """সব টেনেন্ট list করুন"""
        try:
            if active_only:
                query = "SELECT id, name, domain, status FROM tenants WHERE status = 'active'"
                results = self.db.fetch_all(query)
            else:
                query = "SELECT id, name, domain, status FROM tenants"
                results = self.db.fetch_all(query)

            tenants = []
            for row in results:
                tenant = Tenant(row['id'], row['name'], row['domain'], row['status'])
                tenants.append(tenant)

            return tenants

        except Exception as e:
            logger.error(f"Error listing tenants: {e}")
            return []

    def suspend_tenant(self, tenant_id: int) -> bool:
        """টেনেন্ট suspend করুন"""
        try:
            query = "UPDATE tenants SET status = 'suspended' WHERE id = ?"
            self.db.execute(query, (tenant_id,))

            # Cache clear করুন
            if tenant_id in self._tenants_cache:
                del self._tenants_cache[tenant_id]

            logger.info(f"Tenant suspended: {tenant_id}")
            return True

        except Exception as e:
            logger.error(f"Error suspending tenant: {e}")
            return False

    def get_tenant_stats(self, tenant_id: int) -> Dict:
        """টেনেন্টের statistics পান"""
        try:
            stats = {}

            # Users count
            query = "SELECT COUNT(*) as count FROM users WHERE tenant_id = ?"
            result = self.db.fetch_one(query, (tenant_id,))
            stats['users'] = result['count'] if result else 0

            # Sales count
            query = "SELECT COUNT(*) as count FROM sales WHERE tenant_id = ?"
            result = self.db.fetch_one(query, (tenant_id,))
            stats['sales'] = result['count'] if result else 0

            # Customers count
            query = "SELECT COUNT(*) as count FROM customers WHERE tenant_id = ?"
            result = self.db.fetch_one(query, (tenant_id,))
            stats['customers'] = result['count'] if result else 0

            # Products count
            query = "SELECT COUNT(*) as count FROM products WHERE tenant_id = ?"
            result = self.db.fetch_one(query, (tenant_id,))
            stats['products'] = result['count'] if result else 0

            return stats

        except Exception as e:
            logger.error(f"Error getting tenant stats: {e}")
            return {}


class TenantContext:
    """প্রতিটি request এর জন্য টেনেন্ট context"""

    def __init__(self, tenant: Tenant):
        self.tenant = tenant
        self.tenant_id = tenant.tenant_id

    def to_dict(self) -> Dict:
        """Context dict এ convert করুন"""
        return {
            'tenant_id': self.tenant.tenant_id,
            'tenant_name': self.tenant.name,
            'tenant_domain': self.tenant.domain
        }


# Global instance
_tenant_manager = None


def get_tenant_manager() -> TenantManager:
    """গ্লোবাল TenantManager পান"""
    global _tenant_manager
    if _tenant_manager is None:
        _tenant_manager = TenantManager()
    return _tenant_manager


def get_current_tenant() -> Optional[Tenant]:
    """বর্তমান request এর টেনেন্ট পান"""
    if 'tenant' in g:
        return g.tenant
    return None


def get_current_tenant_id() -> Optional[int]:
    """বর্তমান টেনেন্ট ID পান"""
    tenant = get_current_tenant()
    return tenant.tenant_id if tenant else None


def tenant_required(f):
    """
    Tenant requirement decorator

    প্রতিটি request এর জন্য valid tenant নিশ্চিত করে

    Usage:
        @app.route('/api/endpoint')
        @tenant_required
        def endpoint():
            tenant_id = get_current_tenant_id()
            pass
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Domain থেকে host পান
        host = request.host.split(':')[0]  # Port remove করুন

        tenant_manager = get_tenant_manager()
        tenant = tenant_manager.get_tenant_by_domain(host)

        if not tenant:
            logger.warning(f"Unknown tenant domain: {host}")
            return jsonify({
                'success': False,
                'message': 'Invalid tenant',
                'error': 'invalid_tenant'
            }), 403

        if not tenant.is_active():
            logger.warning(f"Inactive tenant: {tenant.tenant_id}")
            return jsonify({
                'success': False,
                'message': 'Tenant is not active',
                'error': 'tenant_inactive'
            }), 403

        # Tenant কে g তে রাখুন (request-local storage)
        g.tenant = tenant
        g.tenant_id = tenant.tenant_id

        return f(*args, **kwargs)

    return decorated_function


def get_tenant_filtered_query(base_query: str, table_alias: str = "t") -> str:
    """
    Query এ tenant filtering যোগ করুন

    Example:
        base = "SELECT * FROM sales"
        filtered = get_tenant_filtered_query(base, "s")
        # Returns: "SELECT * FROM sales s WHERE s.tenant_id = ?"
    """
    tenant_id = get_current_tenant_id()
    if not tenant_id:
        return base_query

    # Simple WHERE clause যোগ করুন (Advanced cases এর জন্য app layer এ modify করুন)
    if "WHERE" in base_query:
        return f"{base_query} AND {table_alias}.tenant_id = {tenant_id}"
    else:
        return f"{base_query} WHERE {table_alias}.tenant_id = {tenant_id}"
