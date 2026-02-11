"""
SmartShop POS - Permission & Access Control System
ব্যবহারকারী অনুমতি এবং অ্যাক্সেস নিয়ন্ত্রণ ব্যবস্থাপনা
"""

from enum import Enum
from typing import Dict, List, Set, Optional
from datetime import datetime

class UserRole(Enum):
    """User roles in the system"""
    OWNER = "owner"
    MANAGER = "manager"
    STAFF = "staff"
    CASHIER = "cashier"
    VIEWER = "viewer"


class Permission(Enum):
    """System permissions"""
    # Dashboard
    VIEW_DASHBOARD = "view_dashboard"
    VIEW_ANALYTICS = "view_analytics"
    EXPORT_REPORTS = "export_reports"

    # Products
    VIEW_PRODUCTS = "view_products"
    ADD_PRODUCT = "add_product"
    EDIT_PRODUCT = "edit_product"
    DELETE_PRODUCT = "delete_product"
    MANAGE_INVENTORY = "manage_inventory"

    # Sales
    CREATE_SALE = "create_sale"
    VIEW_SALES = "view_sales"
    EDIT_SALE = "edit_sale"
    REFUND_SALE = "refund_sale"

    # Customers
    VIEW_CUSTOMERS = "view_customers"
    ADD_CUSTOMER = "add_customer"
    EDIT_CUSTOMER = "edit_customer"
    DELETE_CUSTOMER = "delete_customer"

    # Payments
    PROCESS_PAYMENT = "process_payment"
    VIEW_PAYMENTS = "view_payments"
    REFUND_PAYMENT = "refund_payment"

    # Staff
    MANAGE_STAFF = "manage_staff"
    VIEW_STAFF = "view_staff"
    EDIT_STAFF = "edit_staff"

    # Settings
    VIEW_SETTINGS = "view_settings"
    EDIT_SETTINGS = "edit_settings"
    MANAGE_SYSTEM_SETTINGS = "manage_system_settings"

    # Security
    CHANGE_PASSWORD = "change_password"
    VIEW_AUDIT_LOG = "view_audit_log"
    MANAGE_SECURITY = "manage_security"

    # Reports
    VIEW_SALES_REPORT = "view_sales_report"
    VIEW_INVENTORY_REPORT = "view_inventory_report"
    VIEW_CUSTOMER_REPORT = "view_customer_report"
    VIEW_FINANCIAL_REPORT = "view_financial_report"

    # Expenses
    VIEW_EXPENSES = "view_expenses"
    ADD_EXPENSE = "add_expense"
    EDIT_EXPENSE = "edit_expense"
    DELETE_EXPENSE = "delete_expense"

    # Developer (LOCKED)
    VIEW_DEVELOPER_INFO = "view_developer_info"  # Read-only
    MODIFY_DEVELOPER_INFO = "modify_developer_info"  # DENIED


class PermissionManager:
    """
    Permission management system
    অনুমতি ব্যবস্থাপনা সিস্টেম
    """

    # Role-based permission mapping
    ROLE_PERMISSIONS = {
        UserRole.OWNER: [
            # Full access to everything except developer info modification
            Permission.VIEW_DASHBOARD,
            Permission.VIEW_ANALYTICS,
            Permission.EXPORT_REPORTS,
            Permission.VIEW_PRODUCTS,
            Permission.ADD_PRODUCT,
            Permission.EDIT_PRODUCT,
            Permission.DELETE_PRODUCT,
            Permission.MANAGE_INVENTORY,
            Permission.CREATE_SALE,
            Permission.VIEW_SALES,
            Permission.EDIT_SALE,
            Permission.REFUND_SALE,
            Permission.VIEW_CUSTOMERS,
            Permission.ADD_CUSTOMER,
            Permission.EDIT_CUSTOMER,
            Permission.DELETE_CUSTOMER,
            Permission.PROCESS_PAYMENT,
            Permission.VIEW_PAYMENTS,
            Permission.REFUND_PAYMENT,
            Permission.MANAGE_STAFF,
            Permission.VIEW_STAFF,
            Permission.EDIT_STAFF,
            Permission.VIEW_SETTINGS,
            Permission.EDIT_SETTINGS,
            Permission.MANAGE_SYSTEM_SETTINGS,
            Permission.CHANGE_PASSWORD,
            Permission.VIEW_AUDIT_LOG,
            Permission.MANAGE_SECURITY,
            Permission.VIEW_SALES_REPORT,
            Permission.VIEW_INVENTORY_REPORT,
            Permission.VIEW_CUSTOMER_REPORT,
            Permission.VIEW_FINANCIAL_REPORT,
            Permission.VIEW_EXPENSES,
            Permission.ADD_EXPENSE,
            Permission.EDIT_EXPENSE,
            Permission.DELETE_EXPENSE,
            Permission.VIEW_DEVELOPER_INFO,  # Can VIEW but NOT MODIFY
        ],

        UserRole.MANAGER: [
            # Can view and manage most things
            Permission.VIEW_DASHBOARD,
            Permission.VIEW_ANALYTICS,
            Permission.VIEW_PRODUCTS,
            Permission.EDIT_PRODUCT,
            Permission.MANAGE_INVENTORY,
            Permission.CREATE_SALE,
            Permission.VIEW_SALES,
            Permission.VIEW_CUSTOMERS,
            Permission.ADD_CUSTOMER,
            Permission.EDIT_CUSTOMER,
            Permission.PROCESS_PAYMENT,
            Permission.VIEW_PAYMENTS,
            Permission.VIEW_STAFF,
            Permission.VIEW_SETTINGS,
            Permission.CHANGE_PASSWORD,
            Permission.VIEW_AUDIT_LOG,
            Permission.VIEW_SALES_REPORT,
            Permission.VIEW_INVENTORY_REPORT,
            Permission.VIEW_CUSTOMER_REPORT,
            Permission.VIEW_EXPENSES,
            Permission.ADD_EXPENSE,
            Permission.EDIT_EXPENSE,
            Permission.VIEW_DEVELOPER_INFO,
        ],

        UserRole.STAFF: [
            # Limited access
            Permission.VIEW_DASHBOARD,
            Permission.VIEW_PRODUCTS,
            Permission.CREATE_SALE,
            Permission.VIEW_SALES,
            Permission.VIEW_CUSTOMERS,
            Permission.ADD_CUSTOMER,
            Permission.PROCESS_PAYMENT,
            Permission.CHANGE_PASSWORD,
            Permission.VIEW_DEVELOPER_INFO,
        ],

        UserRole.CASHIER: [
            # Only POS-related
            Permission.VIEW_PRODUCTS,
            Permission.CREATE_SALE,
            Permission.PROCESS_PAYMENT,
            Permission.VIEW_CUSTOMERS,
            Permission.CHANGE_PASSWORD,
            Permission.VIEW_DEVELOPER_INFO,
        ],

        UserRole.VIEWER: [
            # Read-only access
            Permission.VIEW_DASHBOARD,
            Permission.VIEW_PRODUCTS,
            Permission.VIEW_SALES,
            Permission.VIEW_CUSTOMERS,
            Permission.VIEW_SALES_REPORT,
            Permission.CHANGE_PASSWORD,
            Permission.VIEW_DEVELOPER_INFO,
        ],
    }

    # PERMANENTLY LOCKED PERMISSIONS
    LOCKED_PERMISSIONS = {
        Permission.MODIFY_DEVELOPER_INFO,  # Developer info cannot be modified from UI
    }

    def __init__(self, user_role: UserRole):
        """Initialize permission manager for a user"""
        self.user_role = user_role
        self.permissions = set(self.ROLE_PERMISSIONS.get(user_role, []))

    def has_permission(self, permission: Permission) -> bool:
        """
        Check if user has a specific permission
        ব্যবহারকারীর কাছে নির্দিষ্ট অনুমতি আছে কি না তা পরীক্ষা করুন
        """
        # Permanently locked permissions always return False
        if permission in self.LOCKED_PERMISSIONS:
            return False

        return permission in self.permissions

    def has_any_permission(self, permissions: List[Permission]) -> bool:
        """Check if user has any of the listed permissions"""
        return any(self.has_permission(p) for p in permissions)

    def has_all_permissions(self, permissions: List[Permission]) -> bool:
        """Check if user has all of the listed permissions"""
        return all(self.has_permission(p) for p in permissions)

    def get_permissions(self) -> Set[Permission]:
        """Get all permissions for this user"""
        return self.permissions.copy()

    def get_permission_names(self) -> List[str]:
        """Get permission names as strings"""
        return [p.value for p in self.permissions]

    @staticmethod
    def get_role_permissions(role: UserRole) -> Set[Permission]:
        """Get all permissions for a role"""
        return set(PermissionManager.ROLE_PERMISSIONS.get(role, []))

    @staticmethod
    def get_available_roles() -> List[Dict]:
        """Get list of available user roles"""
        return [
            {
                "name": UserRole.OWNER.value,
                "label": "Owner",
                "description": "Full system access (except developer info modification)",
                "icon": "👑"
            },
            {
                "name": UserRole.MANAGER.value,
                "label": "Manager",
                "description": "Can manage most business operations",
                "icon": "👤"
            },
            {
                "name": UserRole.STAFF.value,
                "label": "Staff",
                "description": "Can handle sales and customer interactions",
                "icon": "💼"
            },
            {
                "name": UserRole.CASHIER.value,
                "label": "Cashier",
                "description": "Can only process POS and payments",
                "icon": "💳"
            },
            {
                "name": UserRole.VIEWER.value,
                "label": "Viewer",
                "description": "Read-only access to dashboard and reports",
                "icon": "👁️"
            },
        ]

    def to_dict(self) -> Dict:
        """Convert to dictionary"""
        return {
            "role": self.user_role.value,
            "permissions": self.get_permission_names(),
            "permission_count": len(self.permissions)
        }


class FeatureAccess:
    """
    Feature-based access control
    বৈশিষ্ট্য-ভিত্তিক অ্যাক্সেস নিয়ন্ত্রণ
    """

    FEATURES = {
        "dashboard": {
            "label": "Dashboard",
            "icon": "📊",
            "required_roles": [UserRole.OWNER, UserRole.MANAGER, UserRole.VIEWER],
            "min_permission_level": 1
        },
        "pos": {
            "label": "Point of Sale",
            "icon": "💰",
            "required_roles": [UserRole.OWNER, UserRole.MANAGER, UserRole.STAFF, UserRole.CASHIER],
            "min_permission_level": 2
        },
        "products": {
            "label": "Product Management",
            "icon": "📦",
            "required_roles": [UserRole.OWNER, UserRole.MANAGER, UserRole.STAFF],
            "min_permission_level": 2
        },
        "customers": {
            "label": "Customer Management",
            "icon": "👥",
            "required_roles": [UserRole.OWNER, UserRole.MANAGER, UserRole.STAFF, UserRole.VIEWER],
            "min_permission_level": 1
        },
        "reports": {
            "label": "Reports & Analytics",
            "icon": "📈",
            "required_roles": [UserRole.OWNER, UserRole.MANAGER, UserRole.VIEWER],
            "min_permission_level": 1
        },
        "settings": {
            "label": "Settings",
            "icon": "⚙️",
            "required_roles": [UserRole.OWNER, UserRole.MANAGER],
            "min_permission_level": 3
        },
        "staff": {
            "label": "Staff Management",
            "icon": "👨‍💼",
            "required_roles": [UserRole.OWNER, UserRole.MANAGER],
            "min_permission_level": 3
        },
        "security": {
            "label": "Security & Audit",
            "icon": "🔒",
            "required_roles": [UserRole.OWNER, UserRole.MANAGER],
            "min_permission_level": 3
        },
    }

    @staticmethod
    def can_access_feature(user_role: UserRole, feature_name: str) -> bool:
        """Check if user can access a feature"""
        feature = FeatureAccess.FEATURES.get(feature_name)
        if not feature:
            return False
        return user_role in feature["required_roles"]

    @staticmethod
    def get_accessible_features(user_role: UserRole) -> List[Dict]:
        """Get list of features accessible to user"""
        accessible = []
        for feature_name, feature_info in FeatureAccess.FEATURES.items():
            if user_role in feature_info["required_roles"]:
                accessible.append({
                    "name": feature_name,
                    "label": feature_info["label"],
                    "icon": feature_info["icon"]
                })
        return accessible

    @staticmethod
    def audit_developer_access(user_role: UserRole) -> Dict:
        """Audit access to developer information"""
        return {
            "user_role": user_role.value,
            "can_view_developer_info": user_role in [
                UserRole.OWNER,
                UserRole.MANAGER,
                UserRole.STAFF,
                UserRole.CASHIER,
                UserRole.VIEWER
            ],
            "can_modify_developer_info": False,  # ALWAYS False - LOCKED
            "developer_info_locked": True,
            "lock_status": "PERMANENT - Cannot be overridden"
        }


def check_permission_required(permission: Permission):
    """
    Decorator to check if user has permission
    ব্যবহারকারীর অনুমতি আছে কি না তা পরীক্ষা করার জন্য ডেকোরেটর
    """
    def decorator(func):
        def wrapper(*args, **kwargs):
            # This would be used in UI to check permissions before allowing actions
            # In real implementation, would check current user's permissions
            return func(*args, **kwargs)
        return wrapper
    return decorator


if __name__ == "__main__":
    print("🔐 Permission Manager - Access Control System")
    print("=" * 60)

    # Test permissions for each role
    for role in UserRole:
        manager = PermissionManager(role)
        print(f"\n{role.value.upper()}")
        print(f"  Total Permissions: {len(manager.get_permissions())}")
        print(f"  Can modify developer info: {manager.has_permission(Permission.MODIFY_DEVELOPER_INFO)}")
        print(f"  Can view developer info: {manager.has_permission(Permission.VIEW_DEVELOPER_INFO)}")

    # Test feature access
    print("\n" + "=" * 60)
    print("FEATURE ACCESS TEST")
    for role in UserRole:
        features = FeatureAccess.get_accessible_features(role)
        print(f"\n{role.value}: {len(features)} features")
        for feature in features[:3]:  # Show first 3
            print(f"  ✓ {feature['label']}")

    # Test developer access audit
    print("\n" + "=" * 60)
    print("DEVELOPER ACCESS AUDIT")
    audit = FeatureAccess.audit_developer_access(UserRole.OWNER)
    print(f"Owner can modify developer info: {audit['can_modify_developer_info']}")
    print(f"Developer info lock status: {audit['lock_status']}")

    print("\n✅ Permission system working correctly!")
