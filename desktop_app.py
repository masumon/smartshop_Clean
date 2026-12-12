"""
SmartShop POS - Desktop Application (PyTkinter)
ডেস্কটপ অ্যাপ্লিকেশন - সম্পূর্ণ 11 স্ক্রীন সমর্থন
Complete multi-screen desktop application with modern UI

Entry point: main.py is THE single desktop entry point. Running this
module (or DesktopAppLauncher / SmartShopPOSDesktopApp.run) delegates to
main.main() so there is one login -> dashboard flow. Nothing is removed:
the 11-screen registry, every screen class and the screen-based flow
(run_screen_flow) remain available and reachable.
"""

import importlib
import inspect
import tkinter as tk
from tkinter import messagebox
import logging
from pathlib import Path
from typing import Dict, Any

from version import __version__

# Import security modules
# NOTE: init_security_system lives in security.init_security (not
# re-exported by security/__init__.py) and imports successfully. It is
# imported lazily in _verify_security() so importing this module does not
# run security initialization; initialization happens at startup.
from security import (
    DeveloperCreditLock,
    SettingsDB,
    PermissionManager,
    UserRole,
    verify_no_tampering
)

# UI screen classes are imported lazily (see _login_screen_class /
# _dashboard_screen_class and module __getattr__ below): ui.screen_dashboard
# imports successfully, and lazy loading keeps importing this module from
# loading GUI screen code until a screen is actually needed.
# The names LoginScreen, DashboardScreen, Colors, Typography, Icons,
# Effects, Spacing remain available from this module via __getattr__.
_LAZY_UI_NAMES = {
    "LoginScreen": ("ui.screen_login", "LoginScreen"),
    "DashboardScreen": ("ui.screen_dashboard", "DashboardScreen"),
    "Colors": ("ui.modern_design", "Colors"),
    "Typography": ("ui.modern_design", "Typography"),
    "Icons": ("ui.modern_design", "Icons"),
    "Effects": ("ui.modern_design", "Effects"),
    "Spacing": ("ui.modern_design", "Spacing"),
}


def __getattr__(name):
    if name in _LAZY_UI_NAMES:
        module_name, attr = _LAZY_UI_NAMES[name]
        return getattr(importlib.import_module(module_name), attr)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _login_screen_class():
    return __getattr__("LoginScreen")


def _dashboard_screen_class():
    return __getattr__("DashboardScreen")

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def _resolve_actor(current_user=None, user_data=None, actor_id=None, role=None):
    """Normalize optional actor identity; unknown identity stays unknown."""
    source = current_user if current_user is not None else user_data
    permissions = username = None
    if isinstance(source, bool):
        source = None
    if isinstance(source, int):
        if actor_id is None:
            actor_id = source
    elif isinstance(source, dict):
        if actor_id is None:
            actor_id = source.get('id', source.get('user_id'))
        if role is None:
            role = source.get('role_name') or source.get('role')
        permissions = source.get('permissions')
        username = source.get('username')
    elif source is not None:
        if actor_id is None:
            actor_id = getattr(source, 'id', getattr(source, 'user_id', None))
        if role is None:
            role = getattr(source, 'role_name', None) or getattr(source, 'role', None)
        permissions = getattr(source, 'permissions', None)
        username = getattr(source, 'username', None)
    if role is not None:
        role = str(getattr(role, 'value', role)).strip() or None
    return {'actor_id': actor_id, 'role': role,
            'permissions': permissions, 'username': username}


def _actor_permission(actor, *permissions):
    """(allowed, identity_pending) via auth.permissions; fail closed."""
    actor = actor or {}
    if (actor.get('actor_id') is None and not actor.get('role')
            and not actor.get('permissions')):
        return False, True
    for permission in permissions:
        allowed = None
        if actor.get('actor_id') is not None:
            try:
                from auth.permissions import check_permission
                allowed = bool(check_permission(actor['actor_id'], permission))
            except Exception:
                allowed = None  # fall through to role data below
        if allowed is None:
            try:
                from auth.permissions import role_has_permission
                allowed = bool(role_has_permission(
                    actor.get('role'), permission, actor.get('permissions')))
            except Exception:
                allowed = False
        if allowed:
            return True, False
    return False, False


class SmartShopPOSDesktopApp:
    """
    Main Desktop Application Controller
    মূল ডেস্কটপ অ্যাপ্লিকেশন নিয়ন্ত্রক
    """

    # Available screens (11 total)
    SCREENS = {
        "login": "Login Screen",
        "dashboard": "Main Dashboard",
        "pos": "Point of Sale",
        "products": "Product Management",
        "customers": "Customer Management",
        "expenses": "Expense Management",
        "service": "Service Management",
        "quotations": "Quotations",
        "warranty": "Warranty Management",
        "reports": "Reports & Analytics",
        "settings": "Settings"
    }

    # Screen name -> existing UI window class (module, class), opened as a
    # Toplevel on a parent window. login/dashboard are handled by their
    # screen classes below. Every registry screen is reachable via
    # open_screen(); nothing here invents data.
    SCREEN_WINDOWS = {
        "pos": ("ui.ui_sales", "SalesWindow"),
        "products": ("ui.ui_products", "ProductsWindow"),
        "customers": ("ui.ui_customers", "CustomersWindow"),
        "expenses": ("ui.ui_expenses", "ExpensesWindow"),
        "service": ("ui.ui_services", "ServicesWindow"),
        "quotations": ("ui.ui_quotations", "QuotationsWindow"),
        "warranty": ("ui.ui_warranties", "WarrantiesWindow"),
        "reports": ("ui.ui_reports", "ReportsWindow"),
        "settings": ("ui.ui_settings", "SettingsWindow"),
    }

    def __init__(self, app_root: str = None, current_user=None,
                 user_data=None, actor_id=None, current_role=None):
        """Initialize desktop application.

        Actor identity is optional (backwards compatible). When a user/role
        is known, permission_manager is constructed from that role; when no
        identity is known it honestly stays None (identity pending) and
        screen accessibility denies every screen except login rather than
        silently allowing.
        """
        self.app_root = Path(app_root) if app_root else Path.cwd()
        self.current_user = current_user if current_user is not None else user_data
        self.actor_id = actor_id
        self.current_role = current_role
        self.permission_manager = None
        self._permission_manager_role = None
        self.settings_db = None
        self._login_succeeded = False
        if self.current_role is None:
            self.current_role = self._actor().get('role')
        if self.actor_id is None:
            self.actor_id = self._actor().get('actor_id')
        self._ensure_permission_manager()

    # -- actor identity / permissions --------------------------------------
    def _actor(self):
        return _resolve_actor(self.current_user, None, self.actor_id,
                              role=self.current_role)

    def set_current_user(self, current_user=None, user_data=None,
                         actor_id=None, current_role=None):
        """Record the logged-in user/role and (re)build permission_manager."""
        if current_user is not None or user_data is not None:
            # A newly supplied user replaces the old identity wholesale:
            # never keep a previous user's role/actor_id.
            self.current_user = (current_user if current_user is not None
                                 else user_data)
            actor = _resolve_actor(self.current_user, None, actor_id,
                                   role=current_role)
            self.current_role = actor.get('role')
            self.actor_id = actor.get('actor_id')
        else:
            if actor_id is not None:
                self.actor_id = actor_id
            if current_role is not None:
                self.current_role = current_role
            actor = self._actor()
            if self.current_role is None and actor.get('role'):
                self.current_role = actor['role']
            if self.actor_id is None:
                self.actor_id = actor.get('actor_id')
        self._ensure_permission_manager()
        return self.permission_manager

    def _ensure_permission_manager(self):
        """Construct permission_manager from the known role, if any.

        Returns the manager, or None when no role is known yet (honest
        identity-pending state, documented in __init__).
        """
        role = self._actor().get('role')
        if not role:
            return None
        if (self.permission_manager is not None
                and self._permission_manager_role == role):
            return self.permission_manager
        try:
            self.permission_manager = PermissionManager(role)
            self._permission_manager_role = role
        except Exception as e:
            logger.warning(f"Could not build permission manager for {role!r}: {e}")
            self.permission_manager = None
            self._permission_manager_role = None
        return self.permission_manager

    def _screen_allowed(self, screen_name):
        """(allowed, identity_pending) for a registry screen."""
        if screen_name == "login":
            return True, False
        permissions = self._get_screen_permissions(screen_name)
        if not permissions:
            return True, False
        self._ensure_permission_manager()
        return _actor_permission(self._actor(), *permissions)

        # Verify security system
        self._verify_security()

    def _verify_security(self):
        """Verify and initialize security systems"""
        print("\n" + "=" * 70)
        print("🔒 SMARTSHOP POS DESKTOP APPLICATION - STARTUP")
        print("=" * 70)

        try:
            # Initialize security system
            print("\n[1/3] Initializing Security System...")
            from security.init_security import init_security_system
            security_status = init_security_system(str(self.app_root))
            print(f"      ✅ Security: {security_status['security_level']}")

            # Verify developer credit
            print("[2/3] Verifying Developer Credit Lock...")
            dev_audit = verify_no_tampering()
            print(f"      ✅ Developer: {dev_audit['developer_name']}")
            print(f"      ✅ Lock Status: PERMANENT - CANNOT BE MODIFIED")

            # Initialize database
            print("[3/3] Initializing Settings Database...")
            self.settings_db = SettingsDB(str(self.app_root / "database" / "settings.db"))
            print(f"      ✅ Database: Ready")

            print("\n" + "=" * 70)
            print("✅ STARTUP VERIFICATION COMPLETE - APP READY TO RUN")
            print("=" * 70 + "\n")

        except Exception as e:
            logger.error(f"Security verification failed: {e}")
            messagebox.showerror(
                "Security Error",
                f"Failed to initialize security system:\n{e}"
            )
            raise

    def run(self):
        """Run the desktop application via THE entry point (main.py).

        Delegates to main.main() - the same login -> dashboard flow as
        running main.py directly. The screen-based flow below stays
        available as run_screen_flow().
        """
        from main import main as _main_entry
        return _main_entry()

    def run_screen_flow(self):
        """Run the retained screen-based flow (LoginScreen -> DashboardScreen).

        LoginScreen destroys the root it was given right after calling
        on_login_success, so the dashboard must NOT be built inside that
        callback/root - it would be destroyed immediately. Instead the
        callback only records success, and once the login root's mainloop
        ends a fresh root is created for the dashboard.
        """
        try:
            root = tk.Tk()
            root.protocol("WM_DELETE_WINDOW", self._on_window_close)
            self._show_login_screen(root)
            root.mainloop()

            if self._login_succeeded:
                dashboard_root = tk.Tk()
                dashboard_root.protocol("WM_DELETE_WINDOW", self._on_window_close)
                self._show_dashboard_screen(dashboard_root)
                dashboard_root.mainloop()

        except Exception as e:
            logger.error(f"Application error: {e}")
            messagebox.showerror("Application Error", str(e))

    def open_screen(self, screen_name: str, parent):
        """Open a registry screen on `parent` using its existing UI window.

        Permission is checked first (auth.permissions via the known
        user/role): a denied or identity-pending screen is not opened, an
        honest permission pending/denied message is shown, and None is
        returned. Returns the created window/screen instance otherwise.
        Raises ValueError for an unknown screen name - never fake data.
        """
        if screen_name not in self.SCREENS:
            raise ValueError(f"Unknown screen: {screen_name!r}")
        allowed, pending = self._screen_allowed(screen_name)
        if not allowed:
            needed = ' / '.join(self._get_screen_permissions(screen_name))
            if pending:
                title = "অনুমতি বাকি / permission pending"
                body = ("অনুমতি বাকি / permission pending — বর্তমান ইউজারের "
                        "পরিচয় পাওয়া যায়নি, তাই এই স্ক্রিন খোলা যাবে না। "
                        f"(প্রয়োজন: {needed})")
            else:
                title = "অনুমতি নেই / permission denied"
                body = ("অনুমতি নেই / permission denied — এই স্ক্রিনের "
                        f"অনুমতি আপনার নেই। (প্রয়োজন: {needed})")
            logger.warning(f"open_screen({screen_name!r}) refused: {title}")
            try:
                messagebox.showwarning(title, body)
            except Exception:
                pass  # headless: refusal already logged, screen not opened
            return None
        if screen_name == "login":
            return _login_screen_class()(parent, on_login_success=lambda user=None: self._on_login_success(parent, user))
        if screen_name == "dashboard":
            role = self._actor().get('role') or "user"
            return _dashboard_screen_class()(parent, user_role=role)
        module_name, class_name = self.SCREEN_WINDOWS[screen_name]
        window_class = getattr(importlib.import_module(module_name), class_name)
        # Pass actor identity only to windows that accept it (e.g. settings);
        # every other existing screen keeps its original parent-only call.
        try:
            params = inspect.signature(window_class.__init__).parameters
        except (TypeError, ValueError):
            params = {}
        kwargs = {}
        if 'current_user' in params:
            kwargs['current_user'] = self.current_user
        if 'actor_id' in params:
            kwargs['actor_id'] = self._actor().get('actor_id')
        return window_class(parent, **kwargs)

    def _show_login_screen(self, root: tk.Tk):
        """Display login screen"""
        print("📱 Loading Login Screen...")

        # Clear root
        for widget in root.winfo_children():
            widget.destroy()

        # Create login screen
        login = _login_screen_class()(
            root,
            on_login_success=lambda: self._on_login_success(root)
        )

    def _on_login_success(self, root: tk.Tk, user=None):
        """Handle successful login.

        If the login screen supplies the authenticated user, it is recorded
        (and permission_manager built from its role). Otherwise identity is
        left unknown (None) rather than invented as a fake admin/owner.
        run_screen_flow() builds the dashboard on a fresh root afterwards
        (LoginScreen destroys `root` right after this callback returns).
        """
        self._login_succeeded = True
        if user is not None:
            self.set_current_user(user)
            logger.info("Login succeeded (user/role recorded)")
        else:
            logger.info("Login succeeded (user/role not supplied by LoginScreen)")

    def _show_dashboard_screen(self, root: tk.Tk):
        """Display main dashboard"""
        print("📱 Loading Main Dashboard...")

        # Clear root
        for widget in root.winfo_children():
            widget.destroy()

        # Create dashboard (role label only; unknown role is not upgraded)
        role = self._actor().get('role') or "user"
        dashboard = _dashboard_screen_class()(root, user_role=role)

    def _on_window_close(self):
        """Handle window close"""
        if messagebox.askokcancel("Exit", "Are you sure you want to exit SmartShop POS?"):
            logger.info("Application closed by user")
            import sys
            sys.exit(0)

    def get_available_screens(self) -> Dict[str, str]:
        """Get list of available screens"""
        return self.SCREENS.copy()

    def get_screen_accessibility(self) -> Dict[str, bool]:
        """Real per-screen access map from the known user/role permissions.

        Every registry screen is present. With no known identity only the
        login screen is accessible (permission pending for the rest) -
        never an empty map and never silently all-allowed.
        """
        self._ensure_permission_manager()
        return {screen_name: self._screen_allowed(screen_name)[0]
                for screen_name in self.SCREENS}

    @staticmethod
    def _get_screen_permissions(screen_name: str):
        """Canonical auth.permissions names required for a screen (any-of).

        Service/quotations/warranty map to their real permissions, not a
        VIEW_DASHBOARD placeholder.
        """
        screen_permission_map = {
            "login": [],
            "dashboard": ["view_dashboard"],
            "pos": ["create_sale"],
            "products": ["list_products", "read_product"],
            "customers": ["list_customers", "read_customer"],
            "expenses": ["list_expenses", "view_expense"],
            "service": ["view_service", "list_services"],
            "quotations": ["view_quotation", "list_quotations"],
            "warranty": ["view_warranty"],
            "reports": ["view_report", "export_report"],
            "settings": ["view_settings", "manage_settings"],
        }
        return list(screen_permission_map.get(screen_name, []))

    def verify_developer_credit(self) -> Dict[str, Any]:
        """Verify developer credit is locked"""
        return verify_no_tampering()

    @staticmethod
    def get_application_info() -> Dict[str, str]:
        """Get application information"""
        return {
            "name": "SmartShop POS",
            "version": __version__,
            "developer": "Mumain Ahmed Sumon",
            "company": "ABO Enterprise",
            "license": "Commercial",
            "build": "Enterprise Edition"
        }


class DesktopAppLauncher:
    """
    Desktop Application Launcher
    ডেস্কটপ অ্যাপ্লিকেশন চালু করক
    """

    @staticmethod
    def launch(app_root: str = None):
        """Launch the desktop application via THE entry point (main.py)."""
        try:
            print("\n🚀 SmartShop POS Desktop Application Launcher")
            print("=" * 70)

            # One entry point, one flow: delegate to main.main().
            # (app_root is accepted for compatibility; main.py resolves
            # its own paths. SmartShopPOSDesktopApp remains available.)
            from main import main as _main_entry
            return _main_entry()

        except KeyboardInterrupt:
            print("\n\n⛔ Application interrupted by user")
        except Exception as e:
            print(f"\n❌ Application failed: {e}")
            logger.exception("Fatal application error")
            raise


# Screen classes (Screens 3-11/11)
# Kept under their original names; each is wired to the existing UI window
# for that screen. With a parent window they open the real window; without
# one they state explicitly that a parent is pending - no fake screen/data.

class _WiredScreen:
    """Base: opens the existing UI window for a registry screen."""

    SCREEN_NAME = ""
    WINDOW_MODULE = ""
    WINDOW_CLASS = ""

    def __init__(self, parent=None):
        self.parent = parent
        self.window = None
        self.instance = None
        self.pending_message = None
        if parent is None:
            self.pending_message = (
                f"{self.SCREEN_NAME} screen is wired to "
                f"{self.WINDOW_MODULE}.{self.WINDOW_CLASS}; "
                "a parent window is required to open it (pending parent)."
            )
            return
        window_class = getattr(importlib.import_module(self.WINDOW_MODULE),
                               self.WINDOW_CLASS)
        self.instance = window_class(parent)
        self.window = getattr(self.instance, "window", self.instance)

    @classmethod
    def open(cls, parent):
        """Open this screen on `parent` and return the screen object."""
        return cls(parent)


class POSScreen(_WiredScreen):
    """Point of Sale Screen (Screen 3/11)"""
    SCREEN_NAME = "pos"
    WINDOW_MODULE = "ui.ui_sales"
    WINDOW_CLASS = "SalesWindow"


class ProductManagementScreen(_WiredScreen):
    """Product Management Screen (Screen 4/11)"""
    SCREEN_NAME = "products"
    WINDOW_MODULE = "ui.ui_products"
    WINDOW_CLASS = "ProductsWindow"


class CustomerManagementScreen(_WiredScreen):
    """Customer Management Screen (Screen 5/11)"""
    SCREEN_NAME = "customers"
    WINDOW_MODULE = "ui.ui_customers"
    WINDOW_CLASS = "CustomersWindow"


class ExpenseManagementScreen(_WiredScreen):
    """Expense Management Screen (Screen 6/11)"""
    SCREEN_NAME = "expenses"
    WINDOW_MODULE = "ui.ui_expenses"
    WINDOW_CLASS = "ExpensesWindow"


class ServiceManagementScreen(_WiredScreen):
    """Service Management Screen (Screen 7/11)"""
    SCREEN_NAME = "service"
    WINDOW_MODULE = "ui.ui_services"
    WINDOW_CLASS = "ServicesWindow"


class QuotationScreen(_WiredScreen):
    """Quotation Management Screen (Screen 8/11)"""
    SCREEN_NAME = "quotations"
    WINDOW_MODULE = "ui.ui_quotations"
    WINDOW_CLASS = "QuotationsWindow"


class WarrantyScreen(_WiredScreen):
    """Warranty Management Screen (Screen 9/11)"""
    SCREEN_NAME = "warranty"
    WINDOW_MODULE = "ui.ui_warranties"
    WINDOW_CLASS = "WarrantiesWindow"


class ReportsScreen(_WiredScreen):
    """Reports & Analytics Screen (Screen 10/11)"""
    SCREEN_NAME = "reports"
    WINDOW_MODULE = "ui.ui_reports"
    WINDOW_CLASS = "ReportsWindow"


class SettingsScreen(_WiredScreen):
    """Settings Management Screen (Screen 11/11)"""
    SCREEN_NAME = "settings"
    WINDOW_MODULE = "ui.ui_settings"
    WINDOW_CLASS = "SettingsWindow"


if __name__ == "__main__":
    # One entry point: main.py (DesktopAppLauncher delegates to it).
    DesktopAppLauncher.launch()
