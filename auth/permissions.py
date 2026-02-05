"""
SmartShop POS - Permissions & RBAC System
রোল-বেসড অ্যাক্সেস কন্ট্রোল এবং পারমিশন ম্যানেজমেন্ট
"""
import logging
from typing import Dict, List, Set, Optional
from db import get_db

logger = logging.getLogger(__name__)


class Permission:
    """একটি একক permission represent করে"""

    def __init__(self, name: str, description: str = "", resource: str = ""):
        """
        Permission তৈরি করুন

        Args:
            name: Permission নাম (e.g., "create_sale")
            description: বর্ণনা
            resource: Resource type (e.g., "sales", "customers")
        """
        self.name = name
        self.description = description
        self.resource = resource

    def __str__(self):
        return f"Permission({self.name})"

    def __eq__(self, other):
        if isinstance(other, Permission):
            return self.name == other.name
        return self.name == other


# Default Roles and Permissions
def get_default_roles() -> Dict[str, List[str]]:
    """ডিফল্ট roles এবং permissions পান"""
    return {
        "Admin": [
            "create_customer", "read_customer", "update_customer", "delete_customer", "list_customers",
            "create_product", "read_product", "update_product", "delete_product", "list_products",
            "create_sale", "read_sale", "update_sale", "delete_sale", "list_sales",
            "create_user", "read_user", "update_user", "delete_user", "list_users",
            "view_report", "export_report",
            "manage_settings", "manage_roles", "view_logs", "manage_backup"
        ],
        "Salesman": [
            "create_customer", "read_customer", "update_customer", "list_customers",
            "read_product", "list_products",
            "create_sale", "read_sale", "list_sales",
            "view_report"
        ],
        "Manager": [
            "read_customer", "update_customer", "list_customers",
            "create_product", "read_product", "update_product", "list_products",
            "read_sale", "list_sales",
            "view_report", "export_report",
            "view_logs"
        ],
        "Accountant": [
            "read_product", "list_products",
            "read_sale", "list_sales",
            "view_report", "export_report"
        ],
        "Guest": [
            "read_customer", "list_customers",
            "read_product", "list_products",
            "read_sale", "list_sales"
        ]
    }


class PermissionManager:
    """পারমিশন এবং RBAC ম্যানেজ করে"""

    def __init__(self):
        """Initialize permission manager"""
        self.db = get_db()
        self.role_permissions: Dict[str, List[str]] = get_default_roles()
        self._load_roles_from_db()

    def _load_roles_from_db(self):
        """Database থেকে roles লোড করুন"""
        try:
            query = "SELECT name, permissions FROM roles"
            db_roles = self.db.fetch_all(query)

            for db_role in db_roles:
                if db_role['permissions']:
                    permissions = db_role['permissions'].split(',')
                    self.role_permissions[db_role['name']] = [p.strip() for p in permissions]

            logger.debug(f"Loaded {len(db_roles)} roles from database")

        except Exception as e:
            logger.warning(f"Could not load roles from database: {e}")

    def user_has_permission(self, user_id: int, permission: str) -> bool:
        """যাচাই করুন user এর কাছে permission আছে কিনা"""
        try:
            # User এর role পান
            query = "SELECT r.name FROM users u JOIN roles r ON u.role_id = r.id WHERE u.id = ?"
            result = self.db.fetch_one(query, (user_id,))

            if not result:
                return False

            role_name = result['name']
            permissions = self.role_permissions.get(role_name, [])

            return permission in permissions

        except Exception as e:
            logger.error(f"Error checking user permission: {e}")
            return False

    def get_user_permissions(self, user_id: int) -> List[str]:
        """User এর সব permissions পান"""
        try:
            # User এর role পান
            query = "SELECT r.name FROM users u JOIN roles r ON u.role_id = r.id WHERE u.id = ?"
            result = self.db.fetch_one(query, (user_id,))

            if not result:
                return []

            role_name = result['name']
            return self.role_permissions.get(role_name, [])

        except Exception as e:
            logger.error(f"Error getting user permissions: {e}")
            return []

    def create_role(self, role_name: str, permissions: List[str]) -> bool:
        """নতুন role তৈরি করুন"""
        try:
            permissions_str = ','.join(permissions)
            query = "INSERT OR REPLACE INTO roles (name, permissions) VALUES (?, ?)"
            self.db.execute(query, (role_name, permissions_str))

            self.role_permissions[role_name] = permissions
            logger.info(f"Role created: {role_name}")
            return True

        except Exception as e:
            logger.error(f"Error creating role: {e}")
            return False

    def update_role_permissions(self, role_name: str, permissions: List[str]) -> bool:
        """Role এর permissions আপডেট করুন"""
        try:
            permissions_str = ','.join(permissions)
            query = "UPDATE roles SET permissions = ? WHERE name = ?"
            self.db.execute(query, (permissions_str, role_name))

            self.role_permissions[role_name] = permissions
            logger.info(f"Role permissions updated: {role_name}")
            return True

        except Exception as e:
            logger.error(f"Error updating role permissions: {e}")
            return False

    def list_roles(self) -> List[str]:
        """সব roles এর নাম পান"""
        return sorted(list(self.role_permissions.keys()))

    def get_role_permissions(self, role_name: str) -> List[str]:
        """Role এর permissions পান"""
        return self.role_permissions.get(role_name, [])


# Global instance
_permission_manager = None


def get_permission_manager() -> PermissionManager:
    """গ্লোবাল PermissionManager পান"""
    global _permission_manager
    if _permission_manager is None:
        _permission_manager = PermissionManager()
    return _permission_manager


def check_permission(user_id: int, permission: str) -> bool:
    """দ্রুত permission check করুন"""
    manager = get_permission_manager()
    return manager.user_has_permission(user_id, permission)
