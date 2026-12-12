"""SmartShop POS - Customer Groups (Step 5)

Groups are REAL now: creating a customer with a group name stores the
group's id (``customers.customer_group_id``); groups have validated
create/update/delete with duplicate-name protection (case-insensitive)
and a delete guard while customers still belong to the group.

Group mutations are permission-gated per the Step 4 matrix using the
matching customer permissions (``create_customer`` /
``update_customer`` / ``delete_customer`` — there is no separate group
permission in the matrix) when a ``user_id`` actor is given;
``user_id=None`` keeps the legacy unattributed path.
"""
import sqlite3

from db import get_db

_MSG_NO_PERMISSION = "এই কাজের অনুমতি নেই"
_MSG_DUP_NAME = "এই নামে একটি গ্রুপ ইতিমধ্যে আছে"
_MSG_GROUP_NOT_FOUND = "গ্রুপ পাওয়া যায়নি"
_MSG_GROUP_IN_USE = "এই গ্রুপে কাস্টমার আছে — আগে তাদের অন্য গ্রুপে নিন"


class CustomerGroupManager:
    def __init__(self, db=None, permission_manager=None):
        # ``db`` is injectable for tests; the default resolves eagerly so
        # existing callers keep working.
        self.db = db if db is not None else get_db()
        self._permission_manager = permission_manager

    def _require_permission(self, user_id, permission):
        """Return an error dict when the user may not do this, else None.

        ``user_id=None`` is the legacy unattributed path: allowed, so
        older callers that do not pass an actor keep working.
        """
        if user_id is None:
            return None
        if self._permission_manager is not None:
            allowed = self._permission_manager.user_has_permission(
                user_id, permission)
        else:
            from auth.permissions import PermissionManager
            allowed = PermissionManager(
                db=self.db).user_has_permission(user_id, permission)
        if not allowed:
            return {"success": False, "message": _MSG_NO_PERMISSION}
        return None

    @staticmethod
    def _validate(name, discount_percent):
        """Return a Bangla error message, or None when the inputs are OK."""
        if not name or not isinstance(name, str) or len(name.strip()) < 2:
            return "গ্রুপের নাম অবশ্যই ২ অক্ষরের বেশি হতে হবে"
        try:
            discount = float(discount_percent)
        except (TypeError, ValueError):
            return "ছাড় শতাংশ সংখ্যা হতে হবে"
        if discount < 0 or discount > 100:
            return "ছাড় শতাংশ ০ থেকে ১০০-এর মধ্যে হতে হবে"
        return None

    def get_all_groups(self):
        return self.db.fetch_all("SELECT * FROM customer_groups ORDER BY name")

    def get_group_by_id(self, group_id):
        return self.db.fetch_one(
            "SELECT * FROM customer_groups WHERE id = ?", (group_id,))

    def get_group_by_name(self, name):
        """Case-insensitive lookup by name (group names are unique)."""
        if not name or not isinstance(name, str):
            return None
        return self.db.fetch_one(
            "SELECT * FROM customer_groups WHERE name = ? COLLATE NOCASE",
            (name.strip(),))

    def create_group(self, name, discount_percent=0, description="",
                     user_id=None):
        denied = self._require_permission(user_id, "create_customer")
        if denied:
            return denied
        error = self._validate(name, discount_percent)
        if error:
            return {"success": False, "message": error}
        name = name.strip()
        if self.get_group_by_name(name):
            return {"success": False, "message": _MSG_DUP_NAME}
        try:
            group_id = self.db.execute(
                "INSERT INTO customer_groups"
                " (name, discount_percent, description) VALUES (?, ?, ?)",
                (name, float(discount_percent), description or ""))
        except sqlite3.IntegrityError:
            return {"success": False, "message": _MSG_DUP_NAME}
        return {"success": True, "group_id": group_id}

    def update_group(self, group_id, name=None, discount_percent=None,
                     description=None, user_id=None):
        denied = self._require_permission(user_id, "update_customer")
        if denied:
            return denied
        existing = self.get_group_by_id(group_id)
        if not existing:
            return {"success": False, "message": _MSG_GROUP_NOT_FOUND}
        fields = []
        values = []
        if name is not None:
            if not isinstance(name, str) or len(name.strip()) < 2:
                return {"success": False,
                        "message": "গ্রুপের নাম অবশ্যই ২ অক্ষরের বেশি হতে হবে"}
            clash = self.get_group_by_name(name)
            if clash and clash["id"] != group_id:
                return {"success": False, "message": _MSG_DUP_NAME}
            fields.append("name = ?")
            values.append(name.strip())
        if discount_percent is not None:
            try:
                discount = float(discount_percent)
            except (TypeError, ValueError):
                return {"success": False,
                        "message": "ছাড় শতাংশ সংখ্যা হতে হবে"}
            if discount < 0 or discount > 100:
                return {"success": False,
                        "message": "ছাড় শতাংশ ০ থেকে ১০০-এর মধ্যে হতে হবে"}
            fields.append("discount_percent = ?")
            values.append(discount)
        if description is not None:
            fields.append("description = ?")
            values.append(description)
        if not fields:
            return {"success": False, "message": "পরিবর্তন করার মতো কিছু নেই"}
        try:
            values.append(group_id)
            self.db.execute(
                f"UPDATE customer_groups SET {', '.join(fields)} WHERE id = ?",
                tuple(values))
        except sqlite3.IntegrityError:
            return {"success": False, "message": _MSG_DUP_NAME}
        return {"success": True}

    def delete_group(self, group_id, user_id=None):
        denied = self._require_permission(user_id, "delete_customer")
        if denied:
            return denied
        existing = self.get_group_by_id(group_id)
        if not existing:
            return {"success": False, "message": _MSG_GROUP_NOT_FOUND}
        in_use = self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM customers"
            " WHERE customer_group_id = ? AND is_active = 1",
            (group_id,))
        if in_use and in_use.get("c"):
            return {"success": False, "message": _MSG_GROUP_IN_USE}
        self.db.execute("DELETE FROM customer_groups WHERE id = ?",
                        (group_id,))
        return {"success": True}

    def resolve_group_id(self, name, create_if_missing=True):
        """Group name -> id. Creates the group (discount 0) when missing.

        Returns the id, or None for a blank name. Used by
        ``CustomerManager`` so a customer's group is actually stored.
        """
        if not name or not isinstance(name, str) or not name.strip():
            return None
        existing = self.get_group_by_name(name)
        if existing:
            return existing["id"]
        if not create_if_missing:
            return None
        created = self.create_group(name.strip(), 0, "")
        return created.get("group_id")


_customer_group_manager = None


def get_customer_group_manager(db=None):
    global _customer_group_manager
    if _customer_group_manager is None:
        _customer_group_manager = CustomerGroupManager(db=db)
    return _customer_group_manager
