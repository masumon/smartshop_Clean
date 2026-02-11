"""
SmartShop POS Security Module
নিরাপত্তা মডিউল - ডেভেলপার ক্রেডিট লক এবং অনুমতি ব্যবস্থাপনা
"""

from .developer_credit import (
    DeveloperCreditLock,
    SecurityError,
    PermissionError,
    verify_no_tampering,
    get_developer_contact,
    audit_developer_credit
)

from .settings_db import SettingsDB

from .permission_manager import (
    UserRole,
    Permission,
    PermissionManager,
    FeatureAccess,
    check_permission_required
)

__all__ = [
    # Developer Credit
    "DeveloperCreditLock",
    "SecurityError",
    "PermissionError",
    "verify_no_tampering",
    "get_developer_contact",
    "audit_developer_credit",

    # Settings Database
    "SettingsDB",

    # Permission Management
    "UserRole",
    "Permission",
    "PermissionManager",
    "FeatureAccess",
    "check_permission_required",
]

__version__ = "1.0.0"
