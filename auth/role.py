"""
SmartShop POS - Role Management (Step 4)

Canonical roles Admin/Manager/Cashier/Inventory/Service/Viewer are seeded
into the roles table as data (permissions column); custom roles are created
the same way.  Built-in roles can have their permissions edited but cannot
be deleted or renamed; a role still assigned to employees cannot be deleted.
"""
import logging

from auth._common import audit
from auth.permissions import (
    CANONICAL_ROLES, DEFAULT_ROLE_PERMISSIONS, ROLE_DESCRIPTIONS,
    canonical_role_name, parse_permissions, serialize_permissions,
    validate_permissions,
)
from utils import Messages

logger = logging.getLogger(__name__)


class RoleManager:
    """রোল ম্যানেজমেন্ট ক্লাস"""

    def __init__(self, db=None):
        self._db = db

    @property
    def db(self):
        if self._db is None:
            from db import get_db
            self._db = get_db()
        return self._db

    @db.setter
    def db(self, value):
        self._db = value

    # -- seeding -----------------------------------------------------------
    def ensure_default_roles(self):
        """Seed the six canonical roles if missing. Never overwrites edits.

        The pre-existing Admin row (permissions='all') is left as-is;
        parse_permissions expands 'all' to the full matrix.
        """
        try:
            for name in CANONICAL_ROLES:
                self.db.execute(
                    "INSERT OR IGNORE INTO roles (name, description, permissions) "
                    "VALUES (?, ?, ?)",
                    (name, ROLE_DESCRIPTIONS.get(name, ""),
                     serialize_permissions(DEFAULT_ROLE_PERMISSIONS[name])),
                )
            return True
        except Exception as e:
            logger.warning(f"Could not seed default roles: {e}")
            return False

    # -- reads -------------------------------------------------------------
    def _decorate(self, row):
        if not row:
            return None
        result = dict(row)
        result['name'] = canonical_role_name(result.get('name'))
        result['permissions_list'] = parse_permissions(result.get('permissions'))
        result['is_builtin'] = result['name'] in CANONICAL_ROLES
        return result

    def get_all_roles(self):
        """সকল রোল পান (canonical roles seeded first)."""
        self.ensure_default_roles()
        rows = self.db.fetch_all("SELECT * FROM roles ORDER BY name")
        return [self._decorate(row) for row in rows or []]

    def get_role(self, role_id):
        """রোল তথ্য পান by id (or by name when a string is passed)."""
        if isinstance(role_id, str) and not role_id.isdigit():
            return self.get_role_by_name(role_id)
        return self._decorate(
            self.db.fetch_one("SELECT * FROM roles WHERE id = ?", (role_id,)))

    def get_role_by_name(self, name):
        self.ensure_default_roles()
        row = self.db.fetch_one("SELECT * FROM roles WHERE name = ?", (name,))
        if row is None:
            # Case-insensitive fallback for canonical/legacy names.
            canonical = canonical_role_name(name)
            if canonical and canonical != name:
                row = self.db.fetch_one(
                    "SELECT * FROM roles WHERE name = ?", (canonical,))
        return self._decorate(row)

    def resolve_role_id(self, role):
        """Accept a role id or name -> role id or None."""
        if role is None or role == '':
            return None
        if isinstance(role, int) or (isinstance(role, str) and role.isdigit()):
            row = self.get_role(int(role))
            return row['id'] if row else None
        row = self.get_role_by_name(str(role).strip())
        return row['id'] if row else None

    # -- writes ------------------------------------------------------------
    def create_role(self, name, description="", permissions=None,
                    actor_id=None, actor_username=None):
        """নতুন (custom) রোল তৈরি করুন. permissions: list or comma string."""
        name = str(name or '').strip()
        if not name:
            return {'success': False, 'message': 'রোলের নাম প্রয়োজন'}
        ok, parsed, unknown = validate_permissions(permissions or [])
        if not ok:
            return {'success': False,
                    'message': f"অজানা পারমিশন: {', '.join(unknown)}"}
        try:
            self.ensure_default_roles()
            if self.db.fetch_one("SELECT id FROM roles WHERE name = ?", (name,)):
                return {'success': False, 'message': 'এই নামের রোল ইতিমধ্যে আছে'}
            role_id = self.db.execute(
                "INSERT INTO roles (name, description, permissions) VALUES (?, ?, ?)",
                (name, description or "", serialize_permissions(parsed)))
            audit('role_create', actor_id=actor_id, actor_username=actor_username,
                  target_type='role', target_id=role_id,
                  details={'name': name, 'permissions': parsed})
            return {'success': True, 'message': 'রোল তৈরি হয়েছে',
                    'id': role_id, 'role_id': role_id,
                    'role': self.get_role(role_id)}
        except Exception as e:
            logger.error(f"Failed to create role: {e}")
            return {'success': False, 'message': Messages.ERROR_SAVE}

    def update_role(self, role_id, description=None, permissions=None,
                    name=None, actor_id=None, actor_username=None):
        """Update description/permissions (built-ins keep their name)."""
        existing = self.get_role(role_id)
        if not existing:
            return {'success': False, 'message': 'রোল পাওয়া যায়নি'}
        fields, values = [], []
        if name is not None and str(name).strip() != existing['name']:
            if existing['name'] in CANONICAL_ROLES:
                return {'success': False,
                        'message': 'ডিফল্ট রোলের নাম বদলানো যাবে না'}
            fields.append("name = ?")
            values.append(str(name).strip())
        if description is not None:
            fields.append("description = ?")
            values.append(description)
        parsed = None
        if permissions is not None:
            ok, parsed, unknown = validate_permissions(permissions)
            if not ok:
                return {'success': False,
                        'message': f"অজানা পারমিশন: {', '.join(unknown)}"}
            fields.append("permissions = ?")
            values.append(serialize_permissions(parsed))
        if not fields:
            return {'success': False, 'message': 'কোন ফিল্ড আপডেট করার নেই'}
        try:
            values.append(existing['id'])
            self.db.execute(
                f"UPDATE roles SET {', '.join(fields)} WHERE id = ?", tuple(values))
            audit('role_change', actor_id=actor_id, actor_username=actor_username,
                  target_type='role', target_id=existing['id'],
                  details={'name': existing['name'],
                           'permissions': parsed if parsed is not None
                           else existing['permissions_list']})
            return {'success': True, 'message': Messages.SUCCESS_UPDATE,
                    'role': self.get_role(existing['id'])}
        except Exception as e:
            logger.error(f"Failed to update role: {e}")
            return {'success': False, 'message': Messages.ERROR_UPDATE}

    def update_role_permissions(self, role_name, permissions,
                                actor_id=None, actor_username=None):
        role = self.get_role_by_name(role_name)
        if not role:
            return {'success': False, 'message': 'রোল পাওয়া যায়নি'}
        return self.update_role(role['id'], permissions=permissions,
                                actor_id=actor_id, actor_username=actor_username)

    def delete_role(self, role_id, actor_id=None, actor_username=None):
        existing = self.get_role(role_id)
        if not existing:
            return {'success': False, 'message': 'রোল পাওয়া যায়নি'}
        if existing['name'] in CANONICAL_ROLES:
            return {'success': False, 'message': 'ডিফল্ট রোল মোছা যাবে না'}
        try:
            in_use = self.db.fetch_one(
                "SELECT COUNT(*) AS c FROM users WHERE role_id = ?",
                (existing['id'],))
            if in_use and in_use.get('c'):
                return {'success': False,
                        'message': 'এই রোলে কর্মচারী আছে; আগে তাদের রোল বদলান'}
            self.db.execute("DELETE FROM roles WHERE id = ?", (existing['id'],))
            audit('role_delete', actor_id=actor_id, actor_username=actor_username,
                  target_type='role', target_id=existing['id'],
                  details={'name': existing['name']})
            return {'success': True, 'message': Messages.SUCCESS_DELETE}
        except Exception as e:
            logger.error(f"Failed to delete role: {e}")
            return {'success': False, 'message': Messages.ERROR_DELETE}

    def assign_role(self, user_id, role, actor_id=None, actor_username=None):
        """Assign a role (id or name) to an employee; audited as role_change."""
        role_id = self.resolve_role_id(role)
        if role_id is None:
            return {'success': False, 'message': 'রোল পাওয়া যায়নি'}
        user = self.db.fetch_one(
            "SELECT id, username, role_id FROM users WHERE id = ?", (user_id,))
        if not user:
            return {'success': False, 'message': 'ইউজার পাওয়া যায়নি'}
        try:
            self.db.execute(
                "UPDATE users SET role_id = ? WHERE id = ?", (role_id, user_id))
            role_row = self.get_role(role_id)
            audit('role_change', actor_id=actor_id, actor_username=actor_username,
                  target_type='user', target_id=user_id,
                  details={'username': user.get('username'),
                           'from_role_id': user.get('role_id'),
                           'to_role_id': role_id,
                           'to_role': role_row['name'] if role_row else None})
            return {'success': True, 'message': Messages.SUCCESS_UPDATE,
                    'role_id': role_id,
                    'role_name': role_row['name'] if role_row else None}
        except Exception as e:
            logger.error(f"Failed to assign role: {e}")
            return {'success': False, 'message': Messages.ERROR_UPDATE}


_role_manager = None


def get_role_manager():
    global _role_manager
    if _role_manager is None:
        _role_manager = RoleManager()
    return _role_manager


# Legacy module-level name; construction is lazy (no DB touched on import).
role_manager = RoleManager()
