"""
SmartShop POS - Permission & Access Control System (Step 4)
ব্যবহারকারী অনুমতি এবং অ্যাক্সেস নিয়ন্ত্রণ ব্যবস্থাপনা

Canonical roles: Admin, Manager, Cashier, Inventory, Service, Viewer
(legacy Owner/Staff kept).  This enum view stays in sync with the
permissions-as-data matrix in auth.permissions: string permission checks
are canonicalised through the same alias map, and custom role names are
resolved from auth.permissions (DB-backed) when given as strings.
"""

import functools
from enum import Enum
from typing import Dict, List, Optional, Set, Union


class UserRole(Enum):
    """User roles in the system"""
    ADMIN = "admin"
    OWNER = "owner"      # legacy alias of Admin
    MANAGER = "manager"
    CASHIER = "cashier"
    INVENTORY = "inventory"
    SERVICE = "service"
    STAFF = "staff"      # legacy
    VIEWER = "viewer"


class Permission(Enum):
    """System permissions"""
    # Dashboard
    VIEW_DASHBOARD = "view_dashboard"
    VIEW_ANALYTICS = "view_analytics"
    EXPORT_REPORTS = "export_reports"

    # Products / stock
    VIEW_PRODUCTS = "view_products"
    ADD_PRODUCT = "add_product"
    EDIT_PRODUCT = "edit_product"
    DELETE_PRODUCT = "delete_product"
    MANAGE_INVENTORY = "manage_inventory"
    VIEW_STOCK = "view_stock"
    MANAGE_STOCK = "manage_stock"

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

    # Service / repair
    VIEW_SERVICE = "view_service"
    CREATE_SERVICE = "create_service"
    UPDATE_SERVICE = "update_service"
    DELETE_SERVICE = "delete_service"
    MANAGE_SERVICE = "manage_service"

    # Staff / roles
    MANAGE_STAFF = "manage_staff"
    VIEW_STAFF = "view_staff"
    EDIT_STAFF = "edit_staff"
    MANAGE_USERS = "manage_users"
    MANAGE_ROLES = "manage_roles"
    VIEW_ROLES = "view_roles"

    # Settings
    VIEW_SETTINGS = "view_settings"
    EDIT_SETTINGS = "edit_settings"
    MANAGE_SETTINGS = "manage_settings"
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
    VIEW_PROFIT_REPORT = "view_profit_report"

    # Expenses
    VIEW_EXPENSES = "view_expenses"
    ADD_EXPENSE = "add_expense"
    EDIT_EXPENSE = "edit_expense"
    DELETE_EXPENSE = "delete_expense"

    # Developer (LOCKED)
    VIEW_DEVELOPER_INFO = "view_developer_info"  # Read-only
    MODIFY_DEVELOPER_INFO = "modify_developer_info"  # DENIED


def _canonical(name) -> str:
    try:
        from auth.permissions import canonical_permission
        return canonical_permission(name)
    except Exception:
        return str(getattr(name, 'value', name) or '')


def _normalize_role(role) -> Optional[UserRole]:
    if isinstance(role, UserRole):
        return role
    text = str(role or '').strip().lower()
    for member in UserRole:
        if member.value == text or member.name.lower() == text:
            return member
    return None


_ADMIN_PERMISSIONS = [
    Permission.VIEW_DASHBOARD, Permission.VIEW_ANALYTICS,
    Permission.EXPORT_REPORTS,
    Permission.VIEW_PRODUCTS, Permission.ADD_PRODUCT, Permission.EDIT_PRODUCT,
    Permission.DELETE_PRODUCT, Permission.MANAGE_INVENTORY,
    Permission.VIEW_STOCK, Permission.MANAGE_STOCK,
    Permission.CREATE_SALE, Permission.VIEW_SALES, Permission.EDIT_SALE,
    Permission.REFUND_SALE,
    Permission.VIEW_CUSTOMERS, Permission.ADD_CUSTOMER,
    Permission.EDIT_CUSTOMER, Permission.DELETE_CUSTOMER,
    Permission.PROCESS_PAYMENT, Permission.VIEW_PAYMENTS,
    Permission.REFUND_PAYMENT,
    Permission.VIEW_SERVICE, Permission.CREATE_SERVICE,
    Permission.UPDATE_SERVICE, Permission.DELETE_SERVICE,
    Permission.MANAGE_SERVICE,
    Permission.MANAGE_STAFF, Permission.VIEW_STAFF, Permission.EDIT_STAFF,
    Permission.MANAGE_USERS, Permission.MANAGE_ROLES, Permission.VIEW_ROLES,
    Permission.VIEW_SETTINGS, Permission.EDIT_SETTINGS,
    Permission.MANAGE_SETTINGS, Permission.MANAGE_SYSTEM_SETTINGS,
    Permission.CHANGE_PASSWORD, Permission.VIEW_AUDIT_LOG,
    Permission.MANAGE_SECURITY,
    Permission.VIEW_SALES_REPORT, Permission.VIEW_INVENTORY_REPORT,
    Permission.VIEW_CUSTOMER_REPORT, Permission.VIEW_FINANCIAL_REPORT,
    Permission.VIEW_PROFIT_REPORT,
    Permission.VIEW_EXPENSES, Permission.ADD_EXPENSE, Permission.EDIT_EXPENSE,
    Permission.DELETE_EXPENSE,
    Permission.VIEW_DEVELOPER_INFO,  # Can VIEW but NOT MODIFY
]


class PermissionManager:
    """Permission management system / অনুমতি ব্যবস্থাপনা সিস্টেম"""

    ROLE_PERMISSIONS = {
        UserRole.ADMIN: list(_ADMIN_PERMISSIONS),
        UserRole.OWNER: list(_ADMIN_PERMISSIONS),

        UserRole.MANAGER: [
            Permission.VIEW_DASHBOARD, Permission.VIEW_ANALYTICS,
            Permission.EXPORT_REPORTS,
            Permission.VIEW_PRODUCTS, Permission.ADD_PRODUCT,
            Permission.EDIT_PRODUCT, Permission.MANAGE_INVENTORY,
            Permission.VIEW_STOCK, Permission.MANAGE_STOCK,
            Permission.CREATE_SALE, Permission.VIEW_SALES, Permission.EDIT_SALE,
            Permission.REFUND_SALE,
            Permission.VIEW_CUSTOMERS, Permission.ADD_CUSTOMER,
            Permission.EDIT_CUSTOMER,
            Permission.PROCESS_PAYMENT, Permission.VIEW_PAYMENTS,
            Permission.VIEW_SERVICE, Permission.CREATE_SERVICE,
            Permission.UPDATE_SERVICE, Permission.DELETE_SERVICE,
            Permission.MANAGE_SERVICE,
            Permission.VIEW_STAFF, Permission.VIEW_ROLES,
            Permission.VIEW_SETTINGS,
            Permission.CHANGE_PASSWORD, Permission.VIEW_AUDIT_LOG,
            Permission.VIEW_SALES_REPORT, Permission.VIEW_INVENTORY_REPORT,
            Permission.VIEW_CUSTOMER_REPORT, Permission.VIEW_FINANCIAL_REPORT,
            Permission.VIEW_PROFIT_REPORT,
            Permission.VIEW_EXPENSES, Permission.ADD_EXPENSE,
            Permission.EDIT_EXPENSE,
            Permission.VIEW_DEVELOPER_INFO,
        ],

        UserRole.CASHIER: [
            # POS only: no settings, no profit/financial reports.
            Permission.VIEW_DASHBOARD,
            Permission.VIEW_PRODUCTS, Permission.VIEW_STOCK,
            Permission.CREATE_SALE, Permission.VIEW_SALES,
            Permission.VIEW_CUSTOMERS, Permission.ADD_CUSTOMER,
            Permission.EDIT_CUSTOMER,
            Permission.PROCESS_PAYMENT, Permission.VIEW_SERVICE,
            Permission.CHANGE_PASSWORD,
            Permission.VIEW_DEVELOPER_INFO,
        ],

        UserRole.INVENTORY: [
            Permission.VIEW_DASHBOARD,
            Permission.VIEW_PRODUCTS, Permission.ADD_PRODUCT,
            Permission.EDIT_PRODUCT, Permission.MANAGE_INVENTORY,
            Permission.VIEW_STOCK, Permission.MANAGE_STOCK,
            Permission.VIEW_SALES, Permission.VIEW_CUSTOMERS,
            Permission.VIEW_INVENTORY_REPORT,
            Permission.CHANGE_PASSWORD,
            Permission.VIEW_DEVELOPER_INFO,
        ],

        UserRole.SERVICE: [
            Permission.VIEW_DASHBOARD,
            Permission.VIEW_PRODUCTS, Permission.VIEW_STOCK,
            Permission.VIEW_CUSTOMERS,
            Permission.VIEW_SERVICE, Permission.CREATE_SERVICE,
            Permission.UPDATE_SERVICE, Permission.DELETE_SERVICE,
            Permission.MANAGE_SERVICE,
            Permission.CHANGE_PASSWORD,
            Permission.VIEW_DEVELOPER_INFO,
        ],

        UserRole.STAFF: [
            Permission.VIEW_DASHBOARD,
            Permission.VIEW_PRODUCTS, Permission.VIEW_STOCK,
            Permission.CREATE_SALE, Permission.VIEW_SALES,
            Permission.VIEW_CUSTOMERS, Permission.ADD_CUSTOMER,
            Permission.PROCESS_PAYMENT,
            Permission.CHANGE_PASSWORD,
            Permission.VIEW_DEVELOPER_INFO,
        ],

        UserRole.VIEWER: [
            # Read-only access (own password change aside).
            Permission.VIEW_DASHBOARD,
            Permission.VIEW_PRODUCTS, Permission.VIEW_STOCK,
            Permission.VIEW_SALES,
            Permission.VIEW_CUSTOMERS,
            Permission.VIEW_SERVICE,
            Permission.VIEW_SALES_REPORT,
            Permission.CHANGE_PASSWORD,
            Permission.VIEW_DEVELOPER_INFO,
        ],
    }

    LOCKED_PERMISSIONS = {
        Permission.MODIFY_DEVELOPER_INFO,  # Developer info cannot be modified
    }

    def __init__(self, user_role: Union[UserRole, str]):
        """Accept a UserRole, a canonical role name, or a custom role name."""
        normalized = _normalize_role(user_role)
        self.user_role = normalized if normalized is not None else str(user_role)
        self._custom_permission_names: Set[str] = set()
        if normalized is not None:
            self.permissions = set(self.ROLE_PERMISSIONS.get(normalized, []))
        else:
            # Custom role: permissions are data in auth.permissions / DB.
            self.permissions = set()
            try:
                from auth.permissions import get_permission_manager
                names = get_permission_manager().get_role_permissions(str(user_role))
            except Exception:
                names = []
            self._custom_permission_names = {_canonical(n) for n in names}
            for name in names:
                for member in Permission:
                    if _canonical(member.value) == _canonical(name):
                        self.permissions.add(member)

    def has_permission(self, permission: Union[Permission, str]) -> bool:
        """Check if user has a specific permission (enum or string name)."""
        if isinstance(permission, Permission) and permission in self.LOCKED_PERMISSIONS:
            return False
        canonical = _canonical(permission)
        if canonical == 'modify_developer_info':
            return False
        if canonical == 'change_password':
            return True
        if canonical in self._custom_permission_names:
            return True
        granted = {_canonical(p.value) for p in self.permissions}
        # view_report is the auth-side umbrella for report viewing.
        if canonical == 'view_report':
            return bool(granted & {'view_sales_report', 'view_inventory_report',
                                   'view_customer_report', 'view_analytics'})
        return canonical in granted

    def has_any_permission(self, permissions: List) -> bool:
        return any(self.has_permission(p) for p in permissions)

    def has_all_permissions(self, permissions: List) -> bool:
        return all(self.has_permission(p) for p in permissions)

    def get_permissions(self) -> Set[Permission]:
        return self.permissions.copy()

    def get_permission_names(self) -> List[str]:
        names = {p.value for p in self.permissions}
        names |= self._custom_permission_names
        return sorted(names)

    @staticmethod
    def get_role_permissions(role) -> Set[Permission]:
        normalized = _normalize_role(role)
        if normalized is None:
            return set(PermissionManager(str(role)).permissions)
        return set(PermissionManager.ROLE_PERMISSIONS.get(normalized, []))

    @staticmethod
    def get_available_roles() -> List[Dict]:
        return [
            {"name": UserRole.ADMIN.value, "label": "Admin",
             "description": "Full system access (except developer info modification)",
             "icon": "👑"},
            {"name": UserRole.OWNER.value, "label": "Owner",
             "description": "Full system access (except developer info modification)",
             "icon": "👑"},
            {"name": UserRole.MANAGER.value, "label": "Manager",
             "description": "Can manage most business operations", "icon": "👤"},
            {"name": UserRole.CASHIER.value, "label": "Cashier",
             "description": "Can only process POS and payments", "icon": "💳"},
            {"name": UserRole.INVENTORY.value, "label": "Inventory",
             "description": "Products and stock", "icon": "📦"},
            {"name": UserRole.SERVICE.value, "label": "Service",
             "description": "Service/repair jobs and warranty", "icon": "🔧"},
            {"name": UserRole.STAFF.value, "label": "Staff",
             "description": "Can handle sales and customer interactions", "icon": "💼"},
            {"name": UserRole.VIEWER.value, "label": "Viewer",
             "description": "Read-only access to dashboard and reports", "icon": "👁️"},
        ]

    def to_dict(self) -> Dict:
        role_value = (self.user_role.value if isinstance(self.user_role, UserRole)
                      else str(self.user_role))
        return {
            "role": role_value,
            "permissions": self.get_permission_names(),
            "permission_count": len(self.get_permission_names()),
        }


class FeatureAccess:
    """Feature-based access control / বৈশিষ্ট্য-ভিত্তিক অ্যাক্সেস নিয়ন্ত্রণ"""

    FEATURES = {
        "dashboard": {
            "label": "Dashboard", "icon": "📊",
            "required_roles": [UserRole.ADMIN, UserRole.OWNER, UserRole.MANAGER,
                               UserRole.CASHIER, UserRole.INVENTORY,
                               UserRole.SERVICE, UserRole.STAFF, UserRole.VIEWER],
            "min_permission_level": 1,
        },
        "pos": {
            "label": "Point of Sale", "icon": "💰",
            "required_roles": [UserRole.ADMIN, UserRole.OWNER, UserRole.MANAGER,
                               UserRole.STAFF, UserRole.CASHIER],
            "min_permission_level": 2,
        },
        "products": {
            "label": "Product Management", "icon": "📦",
            "required_roles": [UserRole.ADMIN, UserRole.OWNER, UserRole.MANAGER,
                               UserRole.INVENTORY, UserRole.STAFF],
            "min_permission_level": 2,
        },
        "inventory": {
            "label": "Inventory / Stock", "icon": "🏬",
            "required_roles": [UserRole.ADMIN, UserRole.OWNER, UserRole.MANAGER,
                               UserRole.INVENTORY],
            "min_permission_level": 2,
        },
        "service": {
            "label": "Service / Repair", "icon": "🔧",
            "required_roles": [UserRole.ADMIN, UserRole.OWNER, UserRole.MANAGER,
                               UserRole.SERVICE],
            "min_permission_level": 2,
        },
        "customers": {
            "label": "Customer Management", "icon": "👥",
            "required_roles": [UserRole.ADMIN, UserRole.OWNER, UserRole.MANAGER,
                               UserRole.CASHIER, UserRole.STAFF, UserRole.VIEWER],
            "min_permission_level": 1,
        },
        "reports": {
            "label": "Reports & Analytics", "icon": "📈",
            "required_roles": [UserRole.ADMIN, UserRole.OWNER, UserRole.MANAGER,
                               UserRole.VIEWER],
            "min_permission_level": 1,
        },
        "settings": {
            "label": "Settings", "icon": "⚙️",
            "required_roles": [UserRole.ADMIN, UserRole.OWNER],
            "min_permission_level": 3,
        },
        "staff": {
            "label": "Staff Management", "icon": "👨‍💼",
            "required_roles": [UserRole.ADMIN, UserRole.OWNER, UserRole.MANAGER],
            "min_permission_level": 3,
        },
        "security": {
            "label": "Security & Audit", "icon": "🔒",
            "required_roles": [UserRole.ADMIN, UserRole.OWNER],
            "min_permission_level": 3,
        },
    }

    @staticmethod
    def can_access_feature(user_role, feature_name: str) -> bool:
        feature = FeatureAccess.FEATURES.get(feature_name)
        if not feature:
            return False
        normalized = _normalize_role(user_role)
        if normalized is None:
            return False
        # Admin and legacy Owner are the same level.
        if normalized in (UserRole.ADMIN, UserRole.OWNER):
            return bool({UserRole.ADMIN, UserRole.OWNER}
                        & set(feature["required_roles"]))
        return normalized in feature["required_roles"]

    @staticmethod
    def get_accessible_features(user_role) -> List[Dict]:
        accessible = []
        for feature_name, feature_info in FeatureAccess.FEATURES.items():
            if FeatureAccess.can_access_feature(user_role, feature_name):
                accessible.append({
                    "name": feature_name,
                    "label": feature_info["label"],
                    "icon": feature_info["icon"],
                })
        return accessible

    @staticmethod
    def audit_developer_access(user_role) -> Dict:
        normalized = _normalize_role(user_role)
        return {
            "user_role": normalized.value if normalized else str(user_role),
            "can_view_developer_info": normalized in list(UserRole),
            "can_modify_developer_info": False,  # ALWAYS False - LOCKED
            "developer_info_locked": True,
            "lock_status": "PERMANENT - Cannot be overridden",
        }


def check_permission_required(permission):
    """Decorator enforcing a permission for the currently logged-in employee.

    Raises PermissionError when nobody is logged in, the session is locked,
    a first-login password change is pending, or the permission is missing.
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            from auth.login import get_login_manager
            from auth.permissions import check_permission
            login_manager = get_login_manager()
            user = login_manager.get_current_user()
            if not user or login_manager.is_session_locked():
                raise PermissionError('Authentication required')
            if user.get('must_change_password') and _canonical(permission) != 'change_password':
                raise PermissionError('Password change required')
            if not check_permission(user['id'], _canonical(permission)):
                raise PermissionError(f"Permission denied: {permission}")
            return func(*args, **kwargs)
        return wrapper
    return decorator


if __name__ == "__main__":
    print("🔐 Permission Manager - Access Control System")
    print("=" * 60)
    for role in UserRole:
        manager = PermissionManager(role)
        print(f"\n{role.value.upper()}")
        print(f"  Total Permissions: {len(manager.get_permissions())}")
        print(f"  Can modify developer info: {manager.has_permission(Permission.MODIFY_DEVELOPER_INFO)}")
        print(f"  Can view developer info: {manager.has_permission(Permission.VIEW_DEVELOPER_INFO)}")
    print("\n✅ Permission system working correctly!")
