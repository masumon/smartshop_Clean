"""Shared defensive helpers for the auth package (Step 4).

The users table may or may not yet have the Step 4 columns
(must_change_password / failed_login_attempts / locked_until / last_login_at)
depending on whether the parallel DB work has landed.  Everything here
inspects the live schema instead of assuming, so auth works either way.
Audit goes through core.audit when that module exists; otherwise it is a
no-op (plus a small in-memory ring for diagnostics/tests).  Auth code never
creates the audit_log table itself.
"""
import logging
import os
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

_RECENT_AUDIT_EVENTS = []
_MAX_RECENT = 500


def env_int(names, default):
    for name in names:
        raw = os.getenv(name)
        if raw not in (None, ''):
            try:
                return int(raw)
            except (TypeError, ValueError):
                logger.warning("Ignoring non-integer %s", name)
    return default


def now():
    return datetime.now()


def now_str():
    return now().strftime('%Y-%m-%d %H:%M:%S')


def parse_datetime(value):
    """Parse a stored timestamp (several formats) -> naive datetime or None."""
    if value is None or value == '':
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip()
        dt = None
        for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S',
                    '%Y-%m-%d %H:%M:%S.%f', '%Y-%m-%dT%H:%M:%S.%f',
                    '%Y-%m-%d'):
            try:
                dt = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
        if dt is None:
            try:
                dt = datetime.fromisoformat(text.replace('Z', '+00:00'))
            except ValueError:
                return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        # Stored naive values are local time; only aware values land here and
        # converting them to naive UTC keeps comparisons consistent enough
        # for lockout windows.
    return dt


def table_columns(db, table):
    """Live column names for a table (empty set if table/DB unavailable)."""
    try:
        rows = db.fetch_all(f"PRAGMA table_info({table})")
        return {row['name'] for row in rows}
    except Exception as e:  # pragma: no cover - defensive
        logger.debug("table_columns(%s) failed: %s", table, e)
        return set()


def user_columns(db):
    return table_columns(db, 'users')


def update_user_fields(db, user_id, fields):
    """UPDATE users setting only columns that actually exist. Best effort."""
    columns = user_columns(db)
    usable = {k: v for k, v in fields.items() if k in columns}
    if not usable:
        return False
    assignments = ', '.join(f"{key} = ?" for key in usable)
    try:
        db.execute(f"UPDATE users SET {assignments} WHERE id = ?",
                   tuple(usable.values()) + (user_id,))
        return True
    except Exception as e:
        logger.warning("update_user_fields failed for user %s: %s", user_id, e)
        return False


def truthy(value):
    if isinstance(value, str):
        return value.strip().lower() in ('1', 'true', 'yes', 'y')
    return bool(value)


def must_change_password(row):
    """First-login flag from either the new column or password_changed_at."""
    if not row:
        return False
    if 'must_change_password' in row and truthy(row.get('must_change_password')):
        return True
    # Legacy semantics: password_changed_at NULL == never changed == first login.
    if 'password_changed_at' in row and row.get('password_changed_at') is None:
        return True
    return False


def audit(event, actor_id=None, actor_username=None, target_type=None,
          target_id=None, details=None):
    """Record who did what via core.audit if importable, else no-op.

    Never raises and never receives passwords/secrets from callers.
    """
    record = {
        'event': event,
        'actor_id': actor_id,
        'actor_username': actor_username,
        'target_type': target_type,
        'target_id': target_id,
        'details': details or {},
        'at': now_str(),
    }
    _RECENT_AUDIT_EVENTS.append(record)
    del _RECENT_AUDIT_EVENTS[:-_MAX_RECENT]
    try:
        import core.audit as core_audit
    except Exception:
        return False
    fn = None
    for name in ('log_audit', 'audit_log', 'record_audit', 'write_audit',
                 'record', 'log', 'audit'):
        candidate = getattr(core_audit, name, None)
        if callable(candidate):
            fn = candidate
            break
    if fn is None:
        for cls_name in ('AuditLogger', 'AuditLog', 'Auditor'):
            cls = getattr(core_audit, cls_name, None)
            if cls is not None:
                try:
                    instance = cls()
                except Exception:
                    continue
                for name in ('log_audit', 'record', 'log', 'write'):
                    candidate = getattr(instance, name, None)
                    if callable(candidate):
                        fn = candidate
                        break
                if fn is not None:
                    break
    if fn is None:
        return False
    # core.audit.record_audit(db, user_id, action, entity, entity_id, details)
    try:
        import inspect
        params = list(inspect.signature(fn).parameters)
    except (TypeError, ValueError):
        params = []
    if params and params[0] == 'db':
        try:
            from db import get_db
            details = dict(record['details'])
            if actor_username:
                details.setdefault('actor_username', actor_username)
            return bool(fn(get_db(), actor_id, event, target_type,
                           target_id, details))
        except Exception as e:
            logger.warning("core.audit failed for %s: %s", event, e)
            return False
    attempts = (
        lambda: fn(action=event, actor_id=actor_id,
                   actor_username=actor_username, target_type=target_type,
                   target_id=target_id, details=record['details']),
        lambda: fn(event=event, user_id=actor_id, username=actor_username,
                   target_type=target_type, target_id=target_id,
                   details=record['details']),
        lambda: fn(event, actor_id, record['details']),
        lambda: fn(event),
    )
    for attempt in attempts:
        try:
            attempt()
            return True
        except TypeError:
            continue
        except Exception as e:
            logger.warning("core.audit failed for %s: %s", event, e)
            return False
    return False


def recent_audit_events():
    """Copy of the in-memory audit ring (diagnostics/tests only)."""
    return list(_RECENT_AUDIT_EVENTS)


def clear_recent_audit_events():
    _RECENT_AUDIT_EVENTS.clear()
