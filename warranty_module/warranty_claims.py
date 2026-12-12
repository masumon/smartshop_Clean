"""Warranty Claims (Step 5)

A claim can only be opened on an active, unexpired warranty; an expired
warranty is marked ``expired`` when the claim is refused. Claims start
``pending`` and are resolved (``resolved``) or rejected (``rejected``)
exactly once -- a second resolution is refused.
"""
from core.audit import record_audit
from db import get_db
from utils import get_current_datetime
from warranty_module.warranty import WarrantyManager


def _manager(db=None):
    return WarrantyManager(db=db)


def create_claim(warranty_id, description, user_id=None, db=None):
    """Open a claim on an active, unexpired warranty."""
    manager = _manager(db)
    if user_id is not None:
        try:
            from auth.permissions import PermissionManager
            if not PermissionManager(db=manager.db).user_has_permission(
                    user_id, 'create_warranty'):
                return {'success': False, 'message': 'এই কাজের অনুমতি নেই'}
        except Exception:
            return {'success': False, 'message': 'এই কাজের অনুমতি নেই'}
    if not description or not str(description).strip():
        return {'success': False, 'message': 'ক্লেইমের বিবরণ প্রয়োজন'}
    warranty = manager.get_warranty(warranty_id)
    if not warranty:
        return {'success': False, 'message': 'ওয়ারেন্টি পাওয়া যায়নি'}
    if warranty.get('status') == 'void':
        return {'success': False, 'message': 'ওয়ারেন্টি বাতিল করা হয়েছে'}
    if manager.is_expired(warranty):
        manager.db.execute(
            "UPDATE warranties SET status = 'expired' WHERE id = ?"
            " AND status = 'active'", (warranty_id,))
        return {'success': False, 'message': 'ওয়ারেন্টির মেয়াদ শেষ হয়েছে'}
    with manager.db.get_cursor() as cursor:
        cursor.execute(
            "INSERT INTO warranty_claims (warranty_id, claim_description,"
            " claim_status, claimed_at) VALUES (?, ?, 'pending', ?)",
            (warranty_id, str(description).strip(), get_current_datetime()))
        claim_id = cursor.lastrowid
        record_audit(cursor.connection, user_id, 'warranty.claim',
                     'warranty', warranty_id,
                     {'claim_id': claim_id,
                      'description': str(description).strip()})
    return {'success': True, 'claim_id': claim_id}


def get_claims(warranty_id, db=None):
    manager = _manager(db)
    return manager.db.fetch_all(
        "SELECT * FROM warranty_claims WHERE warranty_id = ? ORDER BY id",
        (warranty_id,))


def get_claim(claim_id, db=None):
    manager = _manager(db)
    return manager.db.fetch_one(
        "SELECT * FROM warranty_claims WHERE id = ?", (claim_id,))


def resolve_claim(claim_id, resolution, user_id=None, db=None,
                  claim_status='resolved'):
    """Resolve (default) or reject a pending claim, exactly once."""
    if claim_status not in ('resolved', 'rejected'):
        return {'success': False, 'message': 'অজানা ক্লেইম স্ট্যাটাস'}
    if not resolution or not str(resolution).strip():
        return {'success': False, 'message': 'সিদ্ধান্ত/বিবরণ প্রয়োজন'}
    manager = _manager(db)
    if user_id is not None:
        try:
            from auth.permissions import PermissionManager
            if not PermissionManager(db=manager.db).user_has_permission(
                    user_id, 'update_warranty'):
                return {'success': False, 'message': 'এই কাজের অনুমতি নেই'}
        except Exception:
            return {'success': False, 'message': 'এই কাজের অনুমতি নেই'}
    with manager.db.get_cursor() as cursor:
        cursor.execute(
            "UPDATE warranty_claims SET claim_status = ?, resolution = ?,"
            " resolved_at = ? WHERE id = ? AND claim_status = 'pending'",
            (claim_status, str(resolution).strip(),
             get_current_datetime(), claim_id))
        if cursor.rowcount != 1:
            return {'success': False,
                    'message': 'অপেক্ষমাণ ক্লেইম পাওয়া যায়নি'}
        claim = cursor.execute(
            "SELECT warranty_id FROM warranty_claims WHERE id = ?",
            (claim_id,)).fetchone()
        record_audit(cursor.connection, user_id, 'warranty.claim_resolve',
                     'warranty', claim[0] if claim else None,
                     {'claim_id': claim_id, 'claim_status': claim_status,
                      'resolution': str(resolution).strip()})
    return {'success': True, 'claim_status': claim_status}
