"""
SmartShop POS - Permissions & RBAC System (Step 4)

Permissions are data: the canonical matrix below is seeded into the roles
table (roles.permissions, comma-separated) and the DB row wins once it
exists, so custom roles / edited built-in roles persist.  Code defaults are
the fallback for roles with no DB row (and for the legacy role names).

Canonical roles: Admin, Manager, Cashier, Inventory, Service, Viewer.
Legacy names kept working: Owner (=Admin), Staff, Salesman, Accountant, Guest.
"""
import json
import logging
from typing import Dict, List, Optional

from auth._common import audit

logger = logging.getLogger(__name__)


class Permission:
    """একটি একক permission represent করে (legacy helper, kept)."""

    def __init__(self, name: str, description: str = "", resource: str = ""):
        self.name = name
        self.description = description
        self.resource = resource

    def __str__(self):
        return f"Permission({self.name})"

    def __eq__(self, other):
        if isinstance(other, Permission):
            return self.name == other.name
        return self.name == other

    def __hash__(self):
        return hash(self.name)


# ---------------------------------------------------------------------------
# Permission vocabulary.  Names keep the legacy verb_resource pattern.
# ---------------------------------------------------------------------------
_VIEWER = [
    "view_dashboard",
    "read_customer", "list_customers",
    "read_product", "list_products", "view_stock",
    "read_sale", "list_sales",
    "view_service", "list_services",
    "view_loyalty",
    "view_report",
]

_CASHIER = [
    "view_dashboard",
    "create_customer", "read_customer", "update_customer", "list_customers",
    "read_product", "list_products", "view_stock",
    "create_sale", "read_sale", "list_sales",
    "view_service", "list_services",
    "view_loyalty", "manage_loyalty_earn", "manage_loyalty_redeem",
]

_INVENTORY = [
    "view_dashboard",
    "read_customer", "list_customers",
    "create_product", "read_product", "update_product", "list_products",
    "view_stock", "manage_stock", "manage_inventory",
    "read_sale", "list_sales",
    "view_inventory_report",
]

_SERVICE = [
    "view_dashboard",
    "read_customer", "list_customers",
    "read_product", "list_products", "view_stock",
    "view_service", "create_service", "update_service", "delete_service",
    "manage_service", "list_services",
    "view_warranty", "create_warranty", "update_warranty", "manage_warranty",
]

_MANAGER = [
    "view_dashboard",
    "create_customer", "read_customer", "update_customer", "list_customers",
    "create_product", "read_product", "update_product", "list_products",
    "view_stock", "manage_stock", "manage_inventory",
    "create_sale", "read_sale", "update_sale", "list_sales", "manage_refund",
    "view_service", "create_service", "update_service", "delete_service",
    "manage_service", "list_services",
    "view_warranty", "create_warranty", "update_warranty", "manage_warranty",
    "view_quotation", "create_quotation", "update_quotation", "list_quotations",
    "view_loyalty", "manage_loyalty_earn", "manage_loyalty_redeem",
    "view_expense", "create_expense", "update_expense", "list_expenses",
    "view_report", "export_report", "view_profit_report",
    "view_inventory_report",
    "read_user", "list_users", "view_roles",
    "view_settings", "view_logs",
]

_ADMIN_EXTRA = [
    "delete_customer", "delete_product", "delete_sale", "delete_expense",
    "delete_quotation", "delete_warranty",
    "create_user", "update_user", "delete_user", "manage_users",
    "manage_roles", "manage_settings", "manage_backup", "manage_security",
]

_ADMIN = list(dict.fromkeys(_MANAGER + _ADMIN_EXTRA))

# Legacy roles (kept so existing accounts/tests keep working).
_SALESMAN = [
    "create_customer", "read_customer", "update_customer", "list_customers",
    "read_product", "list_products", "view_stock",
    "create_sale", "read_sale", "list_sales",
    "view_report",
]
_ACCOUNTANT = [
    "view_dashboard",
    "read_product", "list_products", "view_stock",
    "read_sale", "list_sales",
    "view_expense", "list_expenses",
    "view_report", "export_report", "view_profit_report",
]
_GUEST = [
    "read_customer", "list_customers",
    "read_product", "list_products",
    "read_sale", "list_sales",
]
_STAFF = list(dict.fromkeys(_CASHIER + ["view_report"]))

DEFAULT_ROLE_PERMISSIONS: Dict[str, List[str]] = {
    "Admin": _ADMIN,
    "Manager": _MANAGER,
    "Cashier": _CASHIER,
    "Inventory": _INVENTORY,
    "Service": _SERVICE,
    "Viewer": _VIEWER,
    # Legacy aliases
    "Owner": list(_ADMIN),
    "Staff": _STAFF,
    "Salesman": _SALESMAN,
    "Accountant": _ACCOUNTANT,
    "Guest": _GUEST,
}

CANONICAL_ROLES = ["Admin", "Manager", "Cashier", "Inventory", "Service", "Viewer"]

ROLE_DESCRIPTIONS = {
    "Admin": "Full system access (owner)",
    "Manager": "Runs daily operations; no system settings or role management",
    "Cashier": "POS sales and customers only; no settings, no profit reports",
    "Inventory": "Products and stock",
    "Service": "Service/repair jobs and warranty",
    "Viewer": "Read-only",
}

ALL_PERMISSIONS = tuple(dict.fromkeys(
    perm for perms in DEFAULT_ROLE_PERMISSIONS.values() for perm in perms
))

# Known but never granted through role data.
LOCKED_PERMISSIONS = {"modify_developer_info"}
KNOWN_PERMISSIONS = set(ALL_PERMISSIONS) | LOCKED_PERMISSIONS | {"change_password"}

# Friendly / cross-module names mapped onto the canonical vocabulary.
PERMISSION_ALIASES = {
    "settings": "manage_settings",
    "edit_settings": "manage_settings",
    "manage_system_settings": "manage_settings",
    "reports_profit": "view_profit_report",
    "profit_report": "view_profit_report",
    "view_financial_report": "view_profit_report",
    "reports": "view_report",
    "view_analytics": "view_report",
    "export_reports": "export_report",
    "stock": "view_stock",
    "inventory": "manage_inventory",
    "service": "view_service",
    "users": "manage_users",
    "manage_staff": "manage_users",
    "view_staff": "list_users",
    "roles": "manage_roles",
    "process_payment": "create_sale",
    "refund_sale": "manage_refund",
    "view_sales": "list_sales",
    "view_products": "list_products",
    "view_customers": "list_customers",
    "add_product": "create_product",
    "edit_product": "update_product",
    "add_customer": "create_customer",
    "edit_customer": "update_customer",
    "view_expenses": "list_expenses",
    "add_expense": "create_expense",
    "edit_expense": "update_expense",
    "loyalty": "view_loyalty",
    "earn_loyalty": "manage_loyalty_earn",
    "redeem_loyalty": "manage_loyalty_redeem",
    "add_loyalty_points": "manage_loyalty_earn",
    "redeem_loyalty_points": "manage_loyalty_redeem",
    "view_audit_log": "view_logs",
}


def canonical_permission(permission) -> str:
    name = str(getattr(permission, "value", permission) or "").strip()
    return PERMISSION_ALIASES.get(name, name)


def canonical_role_name(name) -> Optional[str]:
    if not name:
        return None
    text = str(name).strip()
    for known in DEFAULT_ROLE_PERMISSIONS:
        if known.lower() == text.lower():
            return known
    return text


def parse_permissions(raw) -> List[str]:
    """Parse roles.permissions: comma list, JSON list, 'all'/'*', or a list."""
    if raw is None:
        return []
    if isinstance(raw, (list, tuple, set)):
        items = [str(item).strip() for item in raw]
    else:
        text = str(raw).strip()
        if not text:
            return []
        if text in ("all", "*"):
            return list(ALL_PERMISSIONS)
        if text.startswith("["):
            try:
                parsed = json.loads(text)
                items = [str(item).strip() for item in parsed]
            except (ValueError, TypeError):
                items = [part.strip() for part in text.split(",")]
        else:
            items = [part.strip() for part in text.split(",")]
    result = []
    for item in items:
        if item in ("all", "*"):
            return list(ALL_PERMISSIONS)
        canonical = canonical_permission(item)
        if canonical and canonical not in result:
            result.append(canonical)
    return result


def serialize_permissions(permissions) -> str:
    return ",".join(parse_permissions(permissions))


def validate_permissions(permissions):
    """Return (ok, canonical_list, unknown_list)."""
    parsed = parse_permissions(permissions)
    unknown = [p for p in parsed if p not in KNOWN_PERMISSIONS]
    return (not unknown), parsed, unknown


def get_default_roles() -> Dict[str, List[str]]:
    """ডিফল্ট roles এবং permissions পান (copy)."""
    return {name: list(perms) for name, perms in DEFAULT_ROLE_PERMISSIONS.items()}


def role_has_permission(role_name, permission, permissions=None) -> bool:
    """Check a role name (or an explicit permission list) without DB access."""
    canonical = canonical_permission(permission)
    if canonical in LOCKED_PERMISSIONS:
        return False
    if canonical == "change_password":
        return True  # every signed-in employee may change their own password
    if permissions is None:
        permissions = DEFAULT_ROLE_PERMISSIONS.get(canonical_role_name(role_name), [])
    granted = parse_permissions(permissions)
    return canonical in granted


class PermissionManager:
    """পারমিশন এবং RBAC ম্যানেজ করে (DB rows win over code defaults)."""

    def __init__(self, db=None):
        self._db = db
        self.role_permissions: Dict[str, List[str]] = get_default_roles()
        self._load_roles_from_db()

    @property
    def db(self):
        if self._db is None:
            from db import get_db
            self._db = get_db()
        return self._db

    @db.setter
    def db(self, value):
        self._db = value

    def refresh(self):
        self.role_permissions = get_default_roles()
        self._load_roles_from_db()
        return self

    def _load_roles_from_db(self):
        try:
            db_roles = self.db.fetch_all("SELECT name, permissions FROM roles")
        except Exception as e:
            logger.warning(f"Could not load roles from database: {e}")
            return
        for db_role in db_roles or []:
            if db_role.get('permissions'):
                name = canonical_role_name(db_role['name'])
                self.role_permissions[name] = parse_permissions(db_role['permissions'])

    # -- checks ------------------------------------------------------------
    def user_has_permission(self, user_id: int, permission: str) -> bool:
        canonical = canonical_permission(permission)
        if canonical in LOCKED_PERMISSIONS:
            return False
        if canonical == "change_password":
            return self._user_is_active(user_id)
        try:
            result = self.db.fetch_one(
                "SELECT r.name AS role_name, r.permissions AS permissions, "
                "u.is_active AS is_active FROM users u "
                "LEFT JOIN roles r ON u.role_id = r.id WHERE u.id = ?",
                (user_id,),
            )
        except Exception as e:
            logger.error(f"Error checking user permission: {e}")
            return False
        if not result or not result.get('is_active'):
            return False
        return canonical in self._permissions_for(result)

    def _user_is_active(self, user_id) -> bool:
        try:
            row = self.db.fetch_one(
                "SELECT is_active FROM users WHERE id = ?", (user_id,))
            return bool(row and row.get('is_active'))
        except Exception:
            return False

    def _permissions_for(self, user_row) -> List[str]:
        # Prefer the live DB row (custom/edited roles), else code defaults.
        if user_row.get('permissions'):
            return parse_permissions(user_row['permissions'])
        role_name = canonical_role_name(user_row.get('role_name'))
        self.refresh()
        return list(self.role_permissions.get(role_name, []))

    def get_user_permissions(self, user_id: int) -> List[str]:
        try:
            result = self.db.fetch_one(
                "SELECT r.name AS role_name, r.permissions AS permissions, "
                "u.is_active AS is_active FROM users u "
                "LEFT JOIN roles r ON u.role_id = r.id WHERE u.id = ?",
                (user_id,),
            )
        except Exception as e:
            logger.error(f"Error getting user permissions: {e}")
            return []
        if not result or not result.get('is_active'):
            return []
        return self._permissions_for(result)

    def get_user_role_name(self, user_id: int) -> Optional[str]:
        try:
            result = self.db.fetch_one(
                "SELECT r.name AS role_name FROM users u "
                "LEFT JOIN roles r ON u.role_id = r.id WHERE u.id = ?",
                (user_id,),
            )
            return canonical_role_name(result['role_name']) if result else None
        except Exception:
            return None

    # -- role data CRUD (bool returns kept for legacy callers) --------------
    def create_role(self, role_name: str, permissions: List[str],
                    description: str = "", actor_id=None,
                    actor_username=None) -> bool:
        try:
            ok, parsed, unknown = validate_permissions(permissions)
            if not ok:
                logger.warning("Unknown permissions for role %s: %s", role_name, unknown)
                return False
            self.db.execute(
                "INSERT OR REPLACE INTO roles (name, description, permissions) "
                "VALUES (?, ?, ?)",
                (str(role_name).strip(), description, serialize_permissions(parsed)),
            )
            self.role_permissions[canonical_role_name(role_name)] = parsed
            audit('role_create', actor_id=actor_id, actor_username=actor_username,
                  target_type='role', target_id=str(role_name).strip(),
                  details={'permissions': parsed})
            return True
        except Exception as e:
            logger.error(f"Error creating role: {e}")
            return False

    def update_role_permissions(self, role_name: str, permissions: List[str],
                                actor_id=None, actor_username=None) -> bool:
        try:
            ok, parsed, unknown = validate_permissions(permissions)
            if not ok:
                logger.warning("Unknown permissions for role %s: %s", role_name, unknown)
                return False
            existing = self.db.fetch_one(
                "SELECT id FROM roles WHERE name = ?", (role_name,))
            if existing:
                self.db.execute(
                    "UPDATE roles SET permissions = ? WHERE name = ?",
                    (serialize_permissions(parsed), role_name))
            else:
                self.db.execute(
                    "INSERT INTO roles (name, description, permissions) VALUES (?, ?, ?)",
                    (role_name, "", serialize_permissions(parsed)))
            self.role_permissions[canonical_role_name(role_name)] = parsed
            audit('role_change', actor_id=actor_id, actor_username=actor_username,
                  target_type='role', target_id=role_name,
                  details={'permissions': parsed})
            return True
        except Exception as e:
            logger.error(f"Error updating role permissions: {e}")
            return False

    def delete_role(self, role_name: str, actor_id=None, actor_username=None) -> bool:
        if canonical_role_name(role_name) in CANONICAL_ROLES:
            return False
        try:
            in_use = self.db.fetch_one(
                "SELECT COUNT(*) AS c FROM users u JOIN roles r ON u.role_id = r.id "
                "WHERE r.name = ?", (role_name,))
            if in_use and in_use.get('c'):
                return False
            self.db.execute("DELETE FROM roles WHERE name = ?", (role_name,))
            self.role_permissions.pop(canonical_role_name(role_name), None)
            audit('role_delete', actor_id=actor_id, actor_username=actor_username,
                  target_type='role', target_id=role_name)
            return True
        except Exception as e:
            logger.error(f"Error deleting role: {e}")
            return False

    def list_roles(self) -> List[str]:
        self.refresh()
        return sorted(self.role_permissions.keys())

    def get_role_permissions(self, role_name: str) -> List[str]:
        self.refresh()
        return list(self.role_permissions.get(canonical_role_name(role_name), []))


_permission_manager = None


def get_permission_manager() -> PermissionManager:
    global _permission_manager
    if _permission_manager is None:
        _permission_manager = PermissionManager()
    return _permission_manager


def reset_permission_manager():
    global _permission_manager
    _permission_manager = None


def check_permission(user_id: int, permission: str) -> bool:
    return get_permission_manager().user_has_permission(user_id, permission)
