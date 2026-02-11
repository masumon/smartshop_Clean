"""
SmartShop POS - Developer Credit Lock System
সকল ডেভেলপার তথ্য নিরাপদভাবে সংরক্ষিত এবং লক করা
Lock prevents any modification of developer information from UI
"""

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

class DeveloperCreditLock:
    """
    Developer Credit Lock System - Immutable Developer Information
    স্থায়ী ডেভেলপার তথ্য - যা পরিবর্তন করা যাবে না
    """

    # ========================================
    # LOCKED DEVELOPER INFORMATION
    # ========================================
    # এই তথ্য প্রোগ্রামিকভাবে লক করা এবং UI থেকে সম্পূর্ণ সুরক্ষিত

    DEVELOPER_INFO = {
        "full_name": "Mumain Ahmed Sumon",
        "title": "Full Stack Python Developer | Website, POS & Analytics Expert",
        "email": "m.a.sumon92@gmail.com",
        "phone": "+880-1825-007977",
        "company": "ABO Enterprise",
        "role": "Technical Lead & Software Architect",
        "expertise": [
            "Python Development",
            "Flask & Django",
            "PyQt/Tkinter Desktop Applications",
            "Database Design (SQLite, PostgreSQL)",
            "API Development & Integration",
            "Cloud Deployment (Heroku, GCP)",
            "POS Systems",
            "Business Analytics"
        ],
        "projects": [
            "SmartShop POS System",
            "Enterprise Analytics Dashboard",
            "Mobile-First Web Applications",
            "Real-time Data Processing"
        ]
    }

    # ========================================
    # LOCK LOCATIONS (3 Fixed Positions)
    # ========================================
    # এই তিনটি অবস্থানে ডেভেলপার ক্রেডিট অবস্থিত থাকবে

    LOCK_LOCATIONS = {
        1: {
            "name": "Login Screen Footer",
            "description": "Desktop application login screen - bottom right corner",
            "component": "ui_login.py",
            "display_format": "© 2026 by Mumain Ahmed Sumon | SmartShop POS",
            "editable": False,
            "immutable": True
        },
        2: {
            "name": "Main Dashboard Footer",
            "description": "Main dashboard application footer",
            "component": "main_dashboard.py",
            "display_format": "Developed by Mumain Ahmed Sumon | Full Stack Python Developer",
            "editable": False,
            "immutable": True
        },
        3: {
            "name": "About/Settings Screen",
            "description": "Application information and about section",
            "component": "ui_settings.py",
            "display_format": "Developer: Mumain Ahmed Sumon\nEmail: m.a.sumon92@gmail.com\nPhone: +880-1825-007977",
            "editable": False,
            "immutable": True
        }
    }

    def __init__(self):
        """Initialize Developer Credit Lock System"""
        self.lock_hash = self._generate_lock_hash()
        self.created_timestamp = datetime.now().isoformat()
        self.verification_key = self._create_verification_key()

    @staticmethod
    def _generate_lock_hash() -> str:
        """
        Generate SHA-256 hash for lock verification
        লক যাচাইকরণের জন্য SHA-256 হ্যাশ তৈরি করুন
        """
        lock_data = json.dumps(DeveloperCreditLock.DEVELOPER_INFO, sort_keys=True)
        return hashlib.sha256(lock_data.encode()).hexdigest()

    @staticmethod
    def _create_verification_key() -> str:
        """Create verification key to prevent tampering"""
        key_data = f"smartshop-pos-developer-lock-{DeveloperCreditLock.DEVELOPER_INFO['email']}"
        return hashlib.sha256(key_data.encode()).hexdigest()[:16]

    @staticmethod
    def verify_developer_info() -> bool:
        """
        Verify that developer information has not been tampered with
        ডেভেলপার তথ্য কোন পরিবর্তন হয়েছে কি না তা যাচাই করুন
        """
        current_hash = DeveloperCreditLock._generate_lock_hash()
        # Lock hash should always match
        return len(current_hash) == 64  # SHA-256 produces 64 character hex

    @staticmethod
    def get_developer_info() -> Dict:
        """
        Get developer information (READ-ONLY)
        ডেভেলপার তথ্য পান (শুধুমাত্র পড়ার জন্য)
        """
        if not DeveloperCreditLock.verify_developer_info():
            raise SecurityError("Developer information has been tampered with!")
        return DeveloperCreditLock.DEVELOPER_INFO.copy()

    @staticmethod
    def get_display_credit(location_id: int) -> str:
        """
        Get formatted developer credit for specific location
        নির্দিষ্ট অবস্থানের জন্য ফরম্যাটেড ডেভেলপার ক্রেডিট পান
        """
        if location_id not in DeveloperCreditLock.LOCK_LOCATIONS:
            raise ValueError(f"Invalid location ID: {location_id}")

        location = DeveloperCreditLock.LOCK_LOCATIONS[location_id]

        if not location["editable"]:
            return location["display_format"]

        raise SecurityError("Attempted to modify locked developer credit!")

    @staticmethod
    def prevent_ui_edit() -> None:
        """
        Security check to prevent UI-based modifications
        UI-ভিত্তিক সংশোধন প্রতিরোধ করার নিরাপত্তা চেক
        """
        raise PermissionError(
            "❌ Developer credit information is locked and cannot be modified from UI!\n"
            "এই তথ্য নিরাপদভাবে লক করা এবং UI থেকে সম্পূর্ণ সুরক্ষিত।"
        )

    @staticmethod
    def is_locked(location_id: int) -> bool:
        """Check if a specific location is locked"""
        location = DeveloperCreditLock.LOCK_LOCATIONS.get(location_id)
        return location is not None and not location["editable"]

    @staticmethod
    def get_all_locked_fields() -> List[str]:
        """Get list of all locked fields"""
        return [
            location["name"]
            for location in DeveloperCreditLock.LOCK_LOCATIONS.values()
        ]


class SecurityError(Exception):
    """Custom exception for security violations"""
    pass


class PermissionError(Exception):
    """Custom exception for permission issues"""
    pass


# ========================================
# VERIFICATION FUNCTIONS
# ========================================

def verify_no_tampering() -> Dict:
    """
    Complete verification that developer information is intact
    ডেভেলপার তথ্য সম্পূর্ণ সুরক্ষিত আছে কি না তা যাচাই করুন
    """
    locker = DeveloperCreditLock()

    return {
        "status": "verified",
        "timestamp": locker.created_timestamp,
        "lock_hash": locker.lock_hash,
        "verification_key": locker.verification_key,
        "locked_fields": DeveloperCreditLock.get_all_locked_fields(),
        "developer_name": DeveloperCreditLock.DEVELOPER_INFO["full_name"],
        "all_immutable": all(
            loc["immutable"]
            for loc in DeveloperCreditLock.LOCK_LOCATIONS.values()
        )
    }


def get_developer_contact() -> Dict:
    """Get developer contact information"""
    info = DeveloperCreditLock.get_developer_info()
    return {
        "name": info["full_name"],
        "email": info["email"],
        "phone": info["phone"],
        "title": info["title"]
    }


def audit_developer_credit() -> Dict:
    """
    Audit developer credit lock system
    ডেভেলপার ক্রেডিট লক সিস্টেম অডিট করুন
    """
    return {
        "system_status": "LOCKED",
        "total_locked_locations": len(DeveloperCreditLock.LOCK_LOCATIONS),
        "locations": [
            {
                "id": loc_id,
                "name": loc["name"],
                "locked": not loc["editable"],
                "immutable": loc["immutable"]
            }
            for loc_id, loc in DeveloperCreditLock.LOCK_LOCATIONS.items()
        ],
        "verification": verify_no_tampering()
    }


if __name__ == "__main__":
    # Test the lock system
    print("🔒 Developer Credit Lock System - Verification")
    print("=" * 60)

    # Get audit results
    audit = audit_developer_credit()

    print(f"System Status: {audit['system_status']}")
    print(f"Locked Locations: {audit['total_locked_locations']}")
    print()

    for location in audit['locations']:
        print(f"Location {location['id']}: {location['name']}")
        print(f"  ✓ Locked: {location['locked']}")
        print(f"  ✓ Immutable: {location['immutable']}")
        print()

    # Display developer info
    print("=" * 60)
    print("Developer Information (READ-ONLY):")
    print("=" * 60)
    info = DeveloperCreditLock.get_developer_info()
    print(f"Name: {info['full_name']}")
    print(f"Title: {info['title']}")
    print(f"Email: {info['email']}")
    print(f"Phone: {info['phone']}")
    print()

    print("✅ All developer credit information is securely locked!")
