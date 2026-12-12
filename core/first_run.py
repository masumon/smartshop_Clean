"""First-run setup: a fresh shop creates its own Admin account.

No demo/default password exists. On a brand-new database (zero users)
the app asks the owner for a username + password (min 10 chars) and
creates the first Admin. Once any user exists this can never run again.
"""
import logging

logger = logging.getLogger(__name__)


def needs_first_run_setup(db=None):
    """True only when the users table is completely empty."""
    if db is None:
        from db import get_db
        db = get_db()
    row = db.fetch_one("SELECT COUNT(*) AS c FROM users")
    return bool(row) and int(row.get("c") or 0) == 0


def create_first_admin(username, password, confirm_password=None,
                       full_name="Administrator", db=None):
    """Create the very first Admin. Refuses if any user already exists."""
    username = str(username or "").strip()
    if not username:
        return {"success": False, "message": "ইউজারনেম দিন"}
    if not password or len(password) < 10:
        return {"success": False,
                "message": "পাসওয়ার্ড কমপক্ষে ১০ অক্ষরের হতে হবে"}
    if confirm_password is not None and password != confirm_password:
        return {"success": False, "message": "দুইবার দেওয়া পাসওয়ার্ড মিলছে না"}
    if not needs_first_run_setup(db):
        return {"success": False,
                "message": "অ্যাকাউন্ট ইতিমধ্যে আছে; প্রথম-সেটআপ আর চলবে না"}
    from auth.user import UserManager
    result = UserManager(db).create_user(
        username, password, full_name or "Administrator",
        role="Admin", must_change_password=False,
        actor_username="first_run_setup")
    if result.get("success"):
        logger.info("First-run Admin account created: %s", username)
    return result
