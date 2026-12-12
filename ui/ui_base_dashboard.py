"""
SmartShop POS - Base Dashboard Class
সব ড্যাশবোর্ডের জন্য unified base class
Common functionality এবং styling এ centralized
"""
import tkinter as tk
from tkinter import ttk, messagebox
from abc import ABC, abstractmethod
import importlib
import inspect
import os
import sys
sys.path.insert(0, '.')
try:
    from version import __version__
except ImportError:  # run from inside ui/ — version.py is in the repo root
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from version import __version__


class BaseDashboard(ABC):
    """
    Base class for all dashboard implementations
    Common UI patterns, color schemes, এবং utility methods
    """

    # Default color scheme
    DEFAULT_COLORS = {
        'sidebar': '#1a1f36',
        'sidebar_hover': '#262d45',
        'main_bg': '#f5f7fa',
        'card_bg': '#ffffff',
        'primary': '#3b82f6',
        'success': '#10b981',
        'warning': '#f59e0b',
        'danger': '#ef4444',
        'info': '#8b5cf6',
        'text_dark': '#1e293b',
        'text_light': '#64748b',
        'border': '#e2e8f0'
    }

    def __init__(self, root, user_data, title="SmartShop POS Dashboard",
                 theme=None):
        """
        Initialize base dashboard

        Args:
            root: Tkinter root window
            user_data: Current user information
            title: Window title
        """
        self.root = root
        self.user = user_data or {}
        self.title = title
        # Step 11: light/dark/professional, remembered between runs.
        from ui.ui_theme import (apply_ttk_theme, clamped_geometry,
                                 load_theme_preference,
                                 normalize_theme_name)
        self.theme_name = (normalize_theme_name(theme) if theme
                           else load_theme_preference())
        self.COLORS = self.get_colors()
        apply_ttk_theme(self.root, self.theme_name)

        # Setup window — responsive: fit the actual screen instead of a
        # fixed 1600x900 that overflows small shop monitors.
        self.root.title(self.title)
        try:
            width, height = clamped_geometry(
                self.root.winfo_screenwidth(),
                self.root.winfo_screenheight(), 1600, 900)
            self.root.geometry(f"{width}x{height}")
            self.root.minsize(min(900, width), min(600, height))
        except Exception:
            self.root.geometry("1600x900")
        try:
            self.root.state('zoomed')  # Windows maximised; X11 raises
        except Exception:
            pass

        # Initialize dashboard
        self.setup_ui()
        self.bind_dashboard_shortcuts()
        self.load_dashboard_data()

    def get_colors(self):
        """
        Get color scheme (can be overridden by subclasses)
        Subclasses can provide custom colors
        """
        from ui.ui_theme import palette_for
        if getattr(self, 'theme_name', 'professional') == 'dark':
            return palette_for('dark')
        if getattr(self, 'theme_name', 'professional') == 'light':
            return palette_for('light')
        return self.DEFAULT_COLORS.copy()

    def toggle_theme(self):
        """Switch light<->dark, remember it, rebuild in place.

        Same user, same menus/screens — only colours change.  Returns
        the new theme name.
        """
        from ui.ui_theme import (apply_ttk_theme, save_theme_preference,
                                 toggled_theme)
        self.theme_name = toggled_theme(self.theme_name)
        save_theme_preference(self.theme_name)
        self.COLORS = self.get_colors()
        apply_ttk_theme(self.root, self.theme_name)
        for widget in self.root.winfo_children():
            widget.destroy()
        self.setup_ui()
        self.load_dashboard_data()
        return self.theme_name

    def refresh_connection_status(self):
        """Update the top-bar online/offline/sync pill (real sync view)."""
        label = getattr(self, 'connection_label', None)
        if label is None:
            return None
        from ui.ui_theme import live_connection_status
        text, colour_key = live_connection_status()
        try:
            label.config(text=text,
                         fg=self.COLORS.get(colour_key,
                                            self.COLORS['text_light']))
        except Exception:
            pass
        return text

    def bind_dashboard_shortcuts(self):
        """Keyboard-first shortcuts (permission gate still runs inside
        open_section): F2 Sales, F3 Products, F4 Customers,
        F5 dashboard refresh, Ctrl+L lock."""
        bindings = {
            '<F2>': lambda e=None: self.open_section("Sales"),
            '<F3>': lambda e=None: self.open_section("Products"),
            '<F4>': lambda e=None: self.open_section("Customers"),
            '<F5>': lambda e=None: self.load_dashboard_data(),
            '<Control-l>': lambda e=None: self.lock_screen(),
        }
        for sequence, handler in bindings.items():
            try:
                self.root.bind(sequence, handler)
            except Exception:
                pass
        return tuple(bindings)

    def setup_ui(self):
        """
        Setup main UI structure
        Template method - calls abstract methods for specific implementations
        """
        # Main container
        main = tk.Frame(self.root, bg=self.COLORS['main_bg'])
        main.pack(fill=tk.BOTH, expand=True)

        # Create sidebar
        self.create_sidebar(main)

        # Create right panel
        right = tk.Frame(main, bg=self.COLORS['main_bg'])
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # Create top bar
        self.create_topbar(right)

        # Create scrollable content area
        self.create_content_area(right)

    def create_sidebar(self, parent):
        """
        Create sidebar with navigation menu
        Subclasses can override for different menu items
        """
        from ui.ui_theme import sidebar_width_for
        try:
            side_w = sidebar_width_for(self.root.winfo_screenwidth())
        except Exception:
            side_w = 260
        sidebar = tk.Frame(parent, bg=self.COLORS['sidebar'], width=side_w)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False)

        # Logo area
        self.create_logo_area(sidebar)

        # Navigation menu
        self.create_menu(sidebar)

        # Bottom area (logout, etc)
        self.create_sidebar_footer(sidebar)

    def create_logo_area(self, sidebar):
        """Logo and app name in sidebar"""
        logo_frame = tk.Frame(sidebar, bg=self.COLORS['sidebar'])
        logo_frame.pack(fill=tk.X, padx=20, pady=20)

        tk.Label(
            logo_frame,
            text="SmartShop POS",
            font=("Arial", 16, "bold"),
            fg=self.COLORS.get('sidebar_text', '#ffffff'),
            bg=self.COLORS['sidebar']
        ).pack()

        tk.Label(
            logo_frame,
            text=f"v{__version__}",
            font=("Arial", 9),
            fg=self.COLORS.get('sidebar_text', '#8b8b8b'),
            bg=self.COLORS['sidebar']
        ).pack()

    @abstractmethod
    def create_menu(self, sidebar):
        """
        Create navigation menu
        Must be implemented by subclasses
        """
        pass

    def create_sidebar_footer(self, sidebar):
        """Sidebar footer with user info and logout"""
        footer = tk.Frame(sidebar, bg=self.COLORS['sidebar_hover'])
        footer.pack(side=tk.BOTTOM, fill=tk.X)

        # User info
        user_name = self.user.get('full_name') or self.user.get('username') or '—'
        tk.Label(
            footer,
            text=f"লগইন করা আছে (Logged in as):\n{user_name}",
            font=("Arial", 9),
            fg=self.COLORS.get('sidebar_text', '#ffffff'),
            bg=self.COLORS['sidebar_hover'],
            justify=tk.LEFT
        ).pack(padx=15, pady=10, fill=tk.X)

        # Lock / logout (existing footer area; no menu removed)
        for text, cmd in (("🔒 লক করুন", self.lock_screen),
                          ("🚪 লগআউট", lambda: self.logout())):
            tk.Button(
                footer, text=text, command=cmd, font=("Arial", 10),
                bg=self.COLORS['sidebar_hover'], fg=self.COLORS.get('sidebar_text', '#ffffff'), anchor="w",
                padx=15, pady=8, relief=tk.FLAT, bd=0, cursor="hand2",
                activebackground=self.COLORS['sidebar'],
                activeforeground=self.COLORS.get('sidebar_text', '#ffffff'),
            ).pack(fill=tk.X, padx=0, pady=1)

    def create_topbar(self, parent):
        """Create top bar with title and user controls"""
        topbar = tk.Frame(parent, bg=self.COLORS['card_bg'], height=60)
        topbar.pack(fill=tk.X, padx=10, pady=10)
        topbar.pack_propagate(False)

        # Title
        tk.Label(
            topbar,
            text=self.get_topbar_title(),
            font=("Arial", 18, "bold"),
            fg=self.COLORS['text_dark'],
            bg=self.COLORS['card_bg']
        ).pack(side=tk.LEFT, padx=20, pady=15)

        # Step 11: theme toggle + honest online/offline/sync pill +
        # refresh.  Every control does something real (no dead buttons).
        from ui.ui_theme import theme_toggle_label
        self.theme_button = tk.Button(
            topbar, text=theme_toggle_label(self.theme_name),
            command=self.toggle_theme, cursor="hand2",
            font=("Arial", 11, "bold"), relief=tk.FLAT, padx=12, pady=8,
            bg=self.COLORS['main_bg'], fg=self.COLORS['text_dark'],
            activebackground=self.COLORS['primary'],
            activeforeground=self.COLORS.get('primary_text', '#ffffff'))
        self.theme_button.pack(side=tk.RIGHT, padx=(5, 15), pady=10)
        tk.Button(
            topbar, text="↻ অবস্থা", command=self.refresh_connection_status,
            cursor="hand2", font=("Arial", 11), relief=tk.FLAT,
            padx=10, pady=8, bg=self.COLORS['main_bg'],
            fg=self.COLORS['text_dark'],
            activebackground=self.COLORS['primary'],
            activeforeground=self.COLORS.get('primary_text', '#ffffff'),
        ).pack(side=tk.RIGHT, padx=5, pady=10)
        self.connection_label = tk.Label(
            topbar, text="", font=("Arial", 10, "bold"),
            fg=self.COLORS['text_light'], bg=self.COLORS['card_bg'])
        self.connection_label.pack(side=tk.RIGHT, padx=10, pady=15)
        self.refresh_connection_status()

    def get_topbar_title(self):
        """Get title for topbar (can be overridden)"""
        return self.title

    def create_content_area(self, parent):
        """Create scrollable content area"""
        canvas = tk.Canvas(parent, bg=self.COLORS['main_bg'], highlightthickness=0)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scrollbar = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=canvas.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        canvas.configure(yscrollcommand=scrollbar.set)

        # Scrollable frame — width follows the canvas so cards stretch
        # responsively instead of staying at their natural width.
        self.content_frame = tk.Frame(canvas, bg=self.COLORS['main_bg'])
        self._content_window = canvas.create_window(
            (0, 0), window=self.content_frame, anchor="nw")

        def on_frame_configure(event=None):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def on_canvas_configure(event=None):
            if event is not None and event.width > 1:
                canvas.itemconfigure(self._content_window,
                                     width=event.width)

        self.content_frame.bind("<Configure>", on_frame_configure)
        canvas.bind("<Configure>", on_canvas_configure)

        # Mouse wheel scrolling (Windows delta + Linux Button-4/5)
        def _on_mousewheel(event):
            delta = getattr(event, 'delta', 0) or 0
            if delta:
                canvas.yview_scroll(int(-1 * (delta / 120)) or
                                    (-1 if delta > 0 else 1), "units")
            elif getattr(event, 'num', None) == 4:
                canvas.yview_scroll(-1, "units")
            elif getattr(event, 'num', None) == 5:
                canvas.yview_scroll(1, "units")
        canvas.bind_all("<MouseWheel>", _on_mousewheel)
        canvas.bind_all("<Button-4>", _on_mousewheel)
        canvas.bind_all("<Button-5>", _on_mousewheel)

    @abstractmethod
    def load_dashboard_data(self):
        """
        Load and display dashboard data
        Must be implemented by subclasses
        """
        pass

    # Common utility methods

    def create_card(self, parent, title, content_func=None):
        """
        Create a dashboard card with title

        Args:
            parent: Parent frame
            title: Card title
            content_func: Optional function to populate card content

        Returns:
            card frame
        """
        card = tk.Frame(parent, bg=self.COLORS['card_bg'], relief=tk.FLAT, bd=1)
        card.pack(fill=tk.BOTH, expand=False, padx=10, pady=10)

        # Title
        title_frame = tk.Frame(card, bg=self.COLORS['primary'])
        title_frame.pack(fill=tk.X)

        tk.Label(
            title_frame,
            text=title,
            font=("Arial", 12, "bold"),
            fg="#ffffff",
            bg=self.COLORS['primary']
        ).pack(padx=15, pady=10, anchor='w')

        # Content
        content = tk.Frame(card, bg=self.COLORS['card_bg'])
        content.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)

        if content_func:
            content_func(content)

        return card

    def show_info(self, title, message):
        """Show info message box"""
        messagebox.showinfo(title, message)

    def show_error(self, title, message):
        """Show error message box"""
        messagebox.showerror(title, message)

    def show_success(self, title, message):
        """Show success message box"""
        messagebox.showinfo(title, message)

    def create_metric_card(self, parent, label, value, color=None):
        """
        Create a metric display card

        Args:
            parent: Parent frame
            label: Metric label
            value: Metric value
            color: Optional color override
        """
        color = color or self.COLORS['primary']

        frame = tk.Frame(parent, bg=self.COLORS['card_bg'], relief=tk.RAISED, bd=1)
        frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Color bar
        bar = tk.Frame(frame, bg=color, height=4)
        bar.pack(fill=tk.X)

        # Label
        tk.Label(
            frame,
            text=label,
            font=("Arial", 10),
            fg=self.COLORS['text_light'],
            bg=self.COLORS['card_bg']
        ).pack(padx=10, pady=(10, 5), anchor='w')

        # Value
        tk.Label(
            frame,
            text=str(value),
            font=("Arial", 18, "bold"),
            fg=self.COLORS['text_dark'],
            bg=self.COLORS['card_bg']
        ).pack(padx=10, pady=(5, 10), anchor='w')

    # --- Existing-screen wiring (shared by subclasses) ---
    # section name -> (module, window class); every entry is an existing screen
    SECTION_WINDOWS = {
        "Sales": ("ui.ui_sales", "SalesWindow"),
        "Products": ("ui.ui_products", "ProductsWindow"),
        "Inventory": ("ui.ui_products", "ProductsWindow"),
        "Customers": ("ui.ui_customers", "CustomersWindow"),
        "Reports": ("ui.ui_reports", "ReportsWindow"),
        "Revenue": ("ui.ui_reports", "ReportsWindow"),
        "Services": ("ui.ui_services", "ServicesWindow"),
        "Payments": ("ui.ui_payment_gateway", "PaymentGatewayWindow"),
        "AI": ("ui.ui_ai_module", "AIModuleWindow"),
        "SMS": ("ui.ui_sms_module", "SMSModuleWindow"),
        "Users": ("ui.ui_user_management", "UserManagementWindow"),
        "Orders": ("ui.ui_online_orders", "OnlineOrderWindow"),
        "Cloud": ("ui.ui_cloud_sync", "CloudSyncWindow"),
        "Backup": ("ui.ui_backup_restore", "BackupRestoreWindow"),
        "Settings": ("ui.ui_settings", "SettingsWindow"),
        "Warranty": ("ui.ui_warranties", "WarrantiesWindow"),
        "Expenses": ("ui.ui_expenses", "ExpensesWindow"),
        "Loyalty": ("ui.ui_loyalty", "LoyaltyWindow"),
        "Quotations": ("ui.ui_quotations", "QuotationsWindow"),
    }

    def show_pending(self, section_name):
        """Honest pending page — no fake data, no dead button."""
        for widget in self.content_frame.winfo_children():
            widget.destroy()
        tk.Label(self.content_frame, text=section_name,
                 font=("Arial", 16, "bold"), fg=self.COLORS['text_dark'],
                 bg=self.COLORS['main_bg']).pack(fill=tk.X, padx=15, pady=15)
        tk.Label(
            self.content_frame,
            text=__import__('ui.ui_theme', fromlist=['pending_message'])
                 .pending_message(section_name),
            font=("Arial", 12), fg=self.COLORS['text_light'],
            bg=self.COLORS['main_bg'], justify=tk.LEFT,
        ).pack(fill=tk.X, padx=15, pady=15)

    # --- Permission gate for open_section (auth.permissions vocabulary) ---
    # section -> any one of these permissions grants access (non-Admin).
    # Sections with no dedicated permission in auth.permissions map to the
    # nearest existing one (Payments/Cloud -> admin-only manage_* perms).
    SECTION_PERMISSIONS = {
        "Sales": ("create_sale",),
        "Products": ("list_products", "read_product"),
        "Inventory": ("view_stock", "list_products"),
        "Customers": ("list_customers", "read_customer"),
        "Reports": ("view_report",),
        "Revenue": ("view_report",),
        "Services": ("view_service", "list_services"),
        "Payments": ("manage_settings",),
        "AI": ("view_report",),
        "SMS": ("view_settings", "manage_settings"),
        "Users": ("manage_users", "list_users"),
        "Orders": ("create_sale",),
        "Cloud": ("manage_backup", "manage_settings"),
        "Backup": ("manage_backup",),
        "Settings": ("manage_settings", "view_settings"),
        "Warranty": ("view_warranty",),
        "Expenses": ("view_expense", "list_expenses"),
        "Loyalty": ("update_customer", "create_customer"),
        "Quotations": ("view_quotation", "list_quotations"),
    }
    # Cashier never opens these, whatever a custom permission list says.
    CASHIER_DENIED_SECTIONS = {"Users", "Settings", "Backup", "Payments"}
    # Viewer is read-only: only these view-oriented sections.
    VIEWER_READONLY_SECTIONS = {
        "Products", "Inventory", "Customers", "Reports", "Revenue",
    }
    # Unknown role (and no explicit permissions): these stay closed.
    SENSITIVE_SECTIONS = {
        "Users", "Settings", "Backup", "Payments", "Cloud", "SMS", "AI",
        "Expenses", "Loyalty",
    }

    def _current_role_and_permissions(self):
        """(canonical role or None, explicit permissions or None).

        Role/permissions come from user_data (role/role_name, permissions/
        role_permissions as set by auth.login); anything unexpected is
        treated as unknown rather than guessed.
        """
        user = self.user if isinstance(self.user, dict) else {}
        role = user.get('role') or user.get('role_name')
        if not role and not isinstance(self.user, dict):
            role = getattr(self.user, 'role', None) or getattr(
                self.user, 'role_name', None)
        permissions = None
        for key in ('permissions', 'role_permissions'):
            if isinstance(user, dict) and user.get(key) is not None:
                permissions = user[key]
                break
        try:
            from auth.permissions import canonical_role_name
            role = canonical_role_name(role)
        except Exception:
            role = str(role).strip().title() if role else None
        return role, permissions

    def _role_has_any_permission(self, role, permissions, wanted):
        """Check via auth.permissions; defensive local fallback if absent."""
        try:
            from auth.permissions import (
                DEFAULT_ROLE_PERMISSIONS, role_has_permission)
        except Exception:
            # No permission module: only the task-level role rules apply.
            if role in ("Admin", "Owner"):
                return True
            if role == "Cashier":
                return True  # hard-denied sections handled by caller
            if role == "Viewer":
                return True  # read-only set handled by caller
            return False
        if permissions is None and role not in DEFAULT_ROLE_PERMISSIONS:
            return False  # unknown role, nothing explicit to check against
        return any(role_has_permission(role, perm, permissions)
                   for perm in wanted)

    def can_open_section(self, section_name):
        """Permission decision for a section (see gate rules above)."""
        role, permissions = self._current_role_and_permissions()
        if role in ("Admin", "Owner"):
            return True
        if role == "Cashier" and section_name in self.CASHIER_DENIED_SECTIONS:
            return False
        if role == "Viewer" and section_name not in self.VIEWER_READONLY_SECTIONS:
            return False
        wanted = self.SECTION_PERMISSIONS.get(section_name)
        if wanted is None:
            return False  # unmapped section: deny, do not guess
        if role is None and permissions is None:
            # Unknown role: sensitive sections closed, others may open.
            return section_name not in self.SENSITIVE_SECTIONS
        try:
            from auth.permissions import DEFAULT_ROLE_PERMISSIONS
            known_role = role in DEFAULT_ROLE_PERMISSIONS
        except Exception:
            known_role = role in ("Manager", "Cashier", "Inventory",
                                  "Service", "Viewer", "Staff", "Salesman",
                                  "Accountant", "Guest")
        if not known_role and permissions is None:
            return section_name not in self.SENSITIVE_SECTIONS
        return self._role_has_any_permission(role, permissions, wanted)

    def show_denied(self, section_name):
        """Bangla permission-denied message; no window is opened."""
        role, _permissions = self._current_role_and_permissions()
        message = (
            "অনুমতি নেই — আপনার ভূমিকা"
            + (f" ({role})" if role else " জানা নেই")
            + " দিয়ে এই অংশ খোলা যাবে না।\n"
            "প্রয়োজন হলে অ্যাডমিনের সাথে যোগাযোগ করুন।"
        )
        content = getattr(self, 'content_frame', None)
        if content is None:
            messagebox.showwarning("অনুমতি নেই", message)
            return False
        for widget in content.winfo_children():
            widget.destroy()
        tk.Label(content, text=section_name,
                 font=("Arial", 16, "bold"), fg=self.COLORS['text_dark'],
                 bg=self.COLORS['main_bg']).pack(fill=tk.X, padx=15, pady=15)
        tk.Label(content, text=message, font=("Arial", 12),
                 fg=self.COLORS['danger'], bg=self.COLORS['main_bg'],
                 justify=tk.LEFT).pack(fill=tk.X, padx=15, pady=15)
        tk.Button(content, text="← Dashboard",
                  command=self.load_dashboard_data, cursor="hand2",
                  font=("Arial", 11)).pack(anchor="w", padx=15, pady=10)
        return False

    def _window_identity_kwargs(self, window_cls):
        """Identity kwargs for constructors that accept them, else {}.

        Sensitive windows (user management/settings/backup/payment)
        accept current_user/user_data/actor_id and gate on that actor;
        forward the dashboard's current identity (self.user, falling
        back to a subclass's user_data) only for the parameter names
        the constructor actually declares. Windows declaring none of
        them are called parent-only, exactly as before. A bare
        **kwargs is not treated as accepting identity.
        """
        identity = getattr(self, 'user', None)
        if not identity:
            identity = getattr(self, 'user_data', None) or identity
        if isinstance(identity, dict):
            actor_id = identity.get('id', identity.get('user_id'))
        elif isinstance(identity, (int, str)):
            actor_id = identity
        else:
            actor_id = getattr(identity, 'id',
                               getattr(identity, 'user_id', None))
        values = {
            'current_user': identity,
            'user_data': identity,
            'actor_id': actor_id,
        }
        try:
            parameters = inspect.signature(window_cls).parameters
        except (TypeError, ValueError):
            return {}
        return {
            name: values[name]
            for name, param in parameters.items()
            if name in values and param.kind in (
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                inspect.Parameter.KEYWORD_ONLY,
            )
        }

    def open_section(self, section_name):
        """Open the existing window for a menu item, else honest pending.

        Permission gate first: a denied role never reaches the window.
        """
        if not self.can_open_section(section_name):
            return self.show_denied(section_name)
        target = self.SECTION_WINDOWS.get(section_name)
        if target:
            try:
                module = importlib.import_module(target[0])
                window_cls = getattr(module, target[1])
                window_cls(self.root,
                           **self._window_identity_kwargs(window_cls))
            except Exception:
                self.show_pending(section_name)
                return False
            for widget in self.content_frame.winfo_children():
                widget.destroy()
            tk.Label(self.content_frame, text=section_name,
                     font=("Arial", 16, "bold"), fg=self.COLORS['text_dark'],
                     bg=self.COLORS['main_bg']).pack(fill=tk.X, padx=15, pady=15)
            tk.Label(self.content_frame, text="স্ক্রিন খোলা হয়েছে।",
                     font=("Arial", 12), fg=self.COLORS['text_light'],
                     bg=self.COLORS['main_bg']).pack(fill=tk.X, padx=15, pady=5)
            tk.Button(self.content_frame, text="← Dashboard",
                      command=self.load_dashboard_data, cursor="hand2",
                      font=("Arial", 11)).pack(anchor="w", padx=15, pady=10)
            return True
        self.show_pending(section_name)
        return False

    def safe_scalar(self, sql):
        """Read one real value via existing db API; None if unavailable."""
        try:
            from db import get_db
            fetch_one = getattr(get_db(), "fetch_one", None)
            if not callable(fetch_one):
                return None
            row = fetch_one(sql)
            if not row:
                return None
            values = list(dict(row).values())
            return values[0] if values else None
        except Exception:
            return None

    @staticmethod
    def fmt_metric(value, prefix=""):
        return "—" if value is None else f"{prefix}{value}"

    def logout(self):
        """Logout via existing login API if present, then close."""
        if messagebox.askyesno("Logout", "Are you sure you want to logout?"):
            try:
                from auth.login import get_login_manager
                logout = getattr(get_login_manager(), "logout", None)
                if callable(logout):
                    logout()
            except Exception:
                pass
            self.root.destroy()

    def lock_screen(self):
        """Lock affordance: re-verify password via existing login API.

        No session-lock API exists, so unlocking re-checks the current
        user's password; if that cannot be verified, say pending instead
        of faking an unlock.
        """
        username = (self.user or {}).get('username')
        try:
            from auth.login import get_login_manager
            login = getattr(get_login_manager(), "login", None)
        except Exception:
            login = None
        if not username or not callable(login):
            messagebox.showinfo(
                "লক", "সংযোগ বাকি / pending — লক করার জন্য লগইন তথ্য পাওয়া যায়নি।")
            return
        win = tk.Toplevel(self.root)
        win.title("🔒 লক করা হয়েছে")
        win.geometry("360x240")
        win.transient(self.root)
        win.grab_set()
        win.protocol("WM_DELETE_WINDOW", lambda: None)  # must unlock/logout
        tk.Label(win, text="🔒 স্ক্রিন লক করা হয়েছে",
                 font=("Arial", 14, "bold")).pack(pady=(20, 5))
        tk.Label(win, text=f"{username} — পাসওয়ার্ড দিয়ে আনলক করুন",
                 font=("Arial", 10)).pack(pady=5)
        pw_entry = tk.Entry(win, show="•", font=("Arial", 12), width=28)
        pw_entry.pack(pady=10, ipady=6)
        pw_entry.focus_set()
        status = tk.Label(win, text="", font=("Arial", 10), fg="#b91c1c",
                          wraplength=320)
        status.pack(pady=5)

        def unlock():
            password = pw_entry.get()
            pw_entry.delete(0, tk.END)
            if not password:
                status.config(text="পাসওয়ার্ড দিন")
                return
            try:
                result = login(username, password)
            except Exception:
                result = None
            if isinstance(result, dict) and result.get('success'):
                win.destroy()
            else:
                msg = (result or {}).get('message') if isinstance(result, dict) else None
                status.config(text=msg or "ভুল পাসওয়ার্ড — আনলক হয়নি")

        pw_entry.bind('<Return>', lambda e: unlock())
        tk.Button(win, text="আনলক করুন", command=unlock, cursor="hand2",
                  font=("Arial", 11, "bold")).pack(pady=5)
        tk.Button(win, text="লগআউট", cursor="hand2",
                  command=lambda: (win.destroy(), self.logout())).pack(pady=2)

    def run(self):
        """Start the dashboard"""
        self.root.mainloop()
