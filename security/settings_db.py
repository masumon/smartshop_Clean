"""
SmartShop POS - Settings Database Schema
সমস্ত ব্যবসায়িক সেটিংস এডিটযোগ্য এবং ডেটাবেসে সংরক্ষিত
All business data editable from UI while keeping developer info locked
"""

import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List

class SettingsDB:
    """
    Settings Database Manager - Handle all editable business data
    সমস্ত ব্যবসায়িক সেটিংস পরিচালনা করুন
    """

    SETTINGS_CATEGORIES = {
        "business": {
            "label": "Business Information",
            "icon": "briefcase",
            "fields": [
                "shop_name",
                "shop_address",
                "shop_phone",
                "shop_email",
                "shop_logo_path",
                "tax_id",
                "business_registration",
                "business_type"
            ]
        },
        "owner": {
            "label": "Owner Information",
            "icon": "user",
            "fields": [
                "owner_name",
                "owner_email",
                "owner_phone",
                "owner_nid"
            ]
        },
        "staff": {
            "label": "Staff Management",
            "icon": "users",
            "fields": [
                "total_staff",
                "staff_list_json"
            ]
        },
        "ui": {
            "label": "User Interface",
            "icon": "palette",
            "fields": [
                "theme_color",
                "theme_dark",
                "theme_light",
                "ui_language",
                "ui_font_size"
            ]
        },
        "payment": {
            "label": "Payment Methods",
            "icon": "credit-card",
            "fields": [
                "payment_methods_json",
                "cash_enabled",
                "bkash_enabled",
                "nagad_enabled",
                "rocket_enabled",
                "stripe_enabled"
            ]
        },
        "notifications": {
            "label": "Notifications",
            "icon": "bell",
            "fields": [
                "sms_enabled",
                "email_enabled",
                "in_app_alerts_enabled",
                "low_stock_alert",
                "expiry_alert_days"
            ]
        },
        "security": {
            "label": "Security Settings",
            "icon": "lock",
            "fields": [
                "session_timeout",
                "password_expiry_days",
                "require_password_change",
                "two_factor_enabled"
            ]
        },
        "backup": {
            "label": "Backup & Sync",
            "icon": "download",
            "fields": [
                "auto_backup_enabled",
                "backup_frequency",
                "backup_retention_days",
                "cloud_sync_enabled"
            ]
        }
    }

    def __init__(self, db_path: str = "database/settings.db"):
        """Initialize settings database"""
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_database()

    def init_database(self) -> None:
        """Initialize database with schema"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Create settings table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category TEXT NOT NULL,
                key TEXT NOT NULL UNIQUE,
                value TEXT,
                type TEXT DEFAULT 'string',
                locked BOOLEAN DEFAULT 0,
                description TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(category, key)
            )
        """)

        # Create settings changelog table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings_changelog (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                setting_key TEXT NOT NULL,
                old_value TEXT,
                new_value TEXT,
                changed_by TEXT,
                reason TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(setting_key) REFERENCES settings(key)
            )
        """)

        # Create staff table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS staff (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE,
                phone TEXT,
                role TEXT DEFAULT 'staff',
                permission_level INTEGER DEFAULT 1,
                is_active BOOLEAN DEFAULT 1,
                hire_date TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Create payment methods table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS payment_methods (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                code TEXT UNIQUE,
                is_enabled BOOLEAN DEFAULT 0,
                provider TEXT,
                config_json TEXT,
                icon_path TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Create UI customization table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS ui_customization (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                theme_name TEXT NOT NULL UNIQUE,
                primary_color TEXT,
                secondary_color TEXT,
                accent_color TEXT,
                dark_mode_enabled BOOLEAN DEFAULT 0,
                custom_logo_path TEXT,
                custom_favicon_path TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.commit()
        conn.close()

        # Load default settings
        self._load_defaults()

    def _load_defaults(self) -> None:
        """Load default settings"""
        defaults = {
            "business": {
                "shop_name": ("SmartShop", "string", "Business shop name"),
                "shop_address": ("Sylhet, Bangladesh", "string", "Business address"),
                "shop_phone": ("+880-1XXX-XXXXXX", "string", "Shop phone number"),
                "shop_email": ("info@smartshop.com", "string", "Shop email"),
                "tax_id": ("", "string", "Tax identification number"),
                "business_registration": ("", "string", "Business registration number"),
                "business_type": ("Retail", "string", "Type of business")
            },
            "owner": {
                "owner_name": ("", "string", "Owner's full name"),
                "owner_email": ("", "string", "Owner's email"),
                "owner_phone": ("", "string", "Owner's phone"),
                "owner_nid": ("", "string", "Owner's NID number")
            },
            "staff": {
                "total_staff": ("0", "integer", "Total number of staff members"),
                "staff_list_json": ("{}", "json", "JSON list of staff members")
            },
            "ui": {
                "theme_color": ("#0B1220", "string", "Primary theme color"),
                "theme_dark": ("#006A4E", "string", "Dark theme color"),
                "theme_light": ("#3B82F6", "string", "Light theme color"),
                "ui_language": ("bn", "string", "UI language (bn/en)"),
                "ui_font_size": ("14", "integer", "Base font size in pixels")
            },
            "payment": {
                "payment_methods_json": (self._default_payment_methods(), "json", "Enabled payment methods"),
                "cash_enabled": ("1", "boolean", "Cash payment enabled"),
                "bkash_enabled": ("0", "boolean", "bKash payment enabled"),
                "nagad_enabled": ("0", "boolean", "Nagad payment enabled"),
                "rocket_enabled": ("0", "boolean", "Rocket payment enabled"),
                "stripe_enabled": ("0", "boolean", "Stripe payment enabled")
            },
            "notifications": {
                "sms_enabled": ("0", "boolean", "SMS notifications enabled"),
                "email_enabled": ("0", "boolean", "Email notifications enabled"),
                "in_app_alerts_enabled": ("1", "boolean", "In-app alerts enabled"),
                "low_stock_alert": ("10", "integer", "Low stock alert threshold"),
                "expiry_alert_days": ("30", "integer", "Days before expiry alert")
            },
            "security": {
                "session_timeout": ("3600", "integer", "Session timeout in seconds"),
                "password_expiry_days": ("90", "integer", "Password expiry days"),
                "require_password_change": ("0", "boolean", "Require periodic password change"),
                "two_factor_enabled": ("0", "boolean", "Two-factor authentication enabled")
            },
            "backup": {
                "auto_backup_enabled": ("1", "boolean", "Automatic backup enabled"),
                "backup_frequency": ("daily", "string", "Backup frequency"),
                "backup_retention_days": ("30", "integer", "Backup retention in days"),
                "cloud_sync_enabled": ("0", "boolean", "Cloud sync enabled")
            }
        }

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        for category, settings in defaults.items():
            for key, (value, type_, description) in settings.items():
                try:
                    cursor.execute("""
                        INSERT INTO settings (category, key, value, type, description)
                        VALUES (?, ?, ?, ?, ?)
                    """, (category, key, value, type_, description))
                except sqlite3.IntegrityError:
                    # Key already exists
                    pass

        conn.commit()
        conn.close()

    @staticmethod
    def _default_payment_methods() -> str:
        """Get default payment methods JSON"""
        methods = [
            {"name": "Cash", "code": "cash", "enabled": True, "icon": "💰"},
            {"name": "bKash", "code": "bkash", "enabled": False, "icon": "📱"},
            {"name": "Nagad", "code": "nagad", "enabled": False, "icon": "📱"},
            {"name": "Rocket", "code": "rocket", "enabled": False, "icon": "📱"},
            {"name": "Stripe", "code": "stripe", "enabled": False, "icon": "💳"}
        ]
        return json.dumps(methods)

    def get_setting(self, key: str, default: Any = None) -> Any:
        """Get a specific setting"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("SELECT value, type FROM settings WHERE key = ?", (key,))
        result = cursor.fetchone()
        conn.close()

        if result:
            value, type_ = result
            return self._parse_value(value, type_)
        return default

    def set_setting(self, key: str, value: Any, changed_by: str = "admin", reason: str = "") -> bool:
        """Set a setting value with changelog"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            # Get old value
            cursor.execute("SELECT value FROM settings WHERE key = ?", (key,))
            old_result = cursor.fetchone()
            old_value = old_result[0] if old_result else None

            # Update setting
            cursor.execute("""
                UPDATE settings SET value = ?, updated_at = CURRENT_TIMESTAMP
                WHERE key = ?
            """, (str(value), key))

            # Log change
            cursor.execute("""
                INSERT INTO settings_changelog (setting_key, old_value, new_value, changed_by, reason)
                VALUES (?, ?, ?, ?, ?)
            """, (key, old_value, str(value), changed_by, reason))

            conn.commit()
            return True
        except Exception as e:
            print(f"Error setting {key}: {e}")
            return False
        finally:
            conn.close()

    def get_category_settings(self, category: str) -> Dict[str, Any]:
        """Get all settings in a category"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute(
            "SELECT key, value, type FROM settings WHERE category = ?",
            (category,)
        )
        results = cursor.fetchall()
        conn.close()

        settings = {}
        for key, value, type_ in results:
            settings[key] = self._parse_value(value, type_)

        return settings

    def get_all_settings(self) -> Dict[str, Dict[str, Any]]:
        """Get all settings organized by category"""
        all_settings = {}
        for category in self.SETTINGS_CATEGORIES.keys():
            all_settings[category] = self.get_category_settings(category)
        return all_settings

    @staticmethod
    def _parse_value(value: str, type_: str) -> Any:
        """Parse value based on type"""
        if type_ == "integer":
            return int(value) if value else 0
        elif type_ == "boolean":
            return value.lower() in ("1", "true", "yes")
        elif type_ == "json":
            return json.loads(value) if value else {}
        else:
            return value

    def add_staff_member(self, name: str, email: str = "", phone: str = "", role: str = "staff") -> bool:
        """Add a staff member"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT INTO staff (name, email, phone, role, hire_date)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (name, email or None, phone or None, role))
            conn.commit()

            # Update total staff count
            cursor.execute("SELECT COUNT(*) FROM staff WHERE is_active = 1")
            count = cursor.fetchone()[0]
            cursor.execute("""
                UPDATE settings SET value = ? WHERE key = 'total_staff'
            """, (str(count),))
            conn.commit()
            return True
        except Exception as e:
            print(f"Error adding staff: {e}")
            return False
        finally:
            conn.close()

    def get_all_staff(self) -> List[Dict]:
        """Get all active staff members"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, name, email, phone, role, permission_level, hire_date
            FROM staff WHERE is_active = 1
            ORDER BY name
        """)

        staff = []
        for row in cursor.fetchall():
            staff.append({
                "id": row[0],
                "name": row[1],
                "email": row[2],
                "phone": row[3],
                "role": row[4],
                "permission_level": row[5],
                "hire_date": row[6]
            })

        conn.close()
        return staff

    def enable_payment_method(self, code: str, enabled: bool = True) -> bool:
        """Enable or disable a payment method"""
        return self.set_setting(
            f"{code}_enabled",
            "1" if enabled else "0",
            changed_by="admin",
            reason=f"Payment method {code} toggled"
        )

    def get_enabled_payment_methods(self) -> List[Dict]:
        """Get list of enabled payment methods"""
        methods = self.get_setting("payment_methods_json", [])
        if isinstance(methods, str):
            methods = json.loads(methods)
        return [m for m in methods if m.get("enabled", False)]

    def export_settings(self) -> Dict:
        """Export all settings as JSON"""
        return {
            "exported_at": datetime.now().isoformat(),
            "settings": self.get_all_settings(),
            "staff": self.get_all_staff(),
            "payment_methods": self.get_enabled_payment_methods()
        }

    def get_audit_log(self, days: int = 7) -> List[Dict]:
        """Get settings audit log"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, setting_key, old_value, new_value, changed_by, reason, created_at
            FROM settings_changelog
            WHERE created_at >= datetime('now', ? || ' days')
            ORDER BY created_at DESC
        """, (f"-{days}",))

        changelog = []
        for row in cursor.fetchall():
            changelog.append({
                "id": row[0],
                "key": row[1],
                "old_value": row[2],
                "new_value": row[3],
                "changed_by": row[4],
                "reason": row[5],
                "timestamp": row[6]
            })

        conn.close()
        return changelog


if __name__ == "__main__":
    # Test the settings database
    print("🗂️  Settings Database - Initialization Test")
    print("=" * 60)

    db = SettingsDB()

    # Test getting settings
    shop_name = db.get_setting("shop_name")
    print(f"Shop Name: {shop_name}")

    # Test setting values
    db.set_setting("shop_name", "MyAwesomeShop", changed_by="admin", reason="Brand update")
    print(f"Updated Shop Name: {db.get_setting('shop_name')}")

    # Get all settings
    print("\nAll Business Settings:")
    business = db.get_category_settings("business")
    for key, value in business.items():
        print(f"  {key}: {value}")

    print("\n✅ Settings database initialized successfully!")
