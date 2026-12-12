"""
SmartShop POS - Login Screen (Screen 1/11)
লগইন স্ক্রিন - ডেভেলপার ক্রেডিট লক করা, নিরাপত্তা সংযুক্ত
Modern, secure login with developer credit locked at bottom right
"""

import tkinter as tk
from tkinter import ttk, messagebox
import threading
from typing import Callable, Optional

from ui.modern_design import Colors, Typography, Effects, Icons, Spacing, ComponentStyles
from security import DeveloperCreditLock, PermissionManager, UserRole

try:
    from version import __version__
except ImportError:  # run from inside ui/ — version.py is in the repo root
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from version import __version__

def _login_status_message(result):
    """Bangla message for locked/disabled/must-change, else server message."""
    if not isinstance(result, dict):
        return None, False
    user = result.get('user') if isinstance(result.get('user'), dict) else {}
    def flag(*names):
        return any(result.get(n) or user.get(n) for n in names)
    if flag('is_locked', 'locked', 'account_locked'):
        return "অ্যাকাউন্ট লক করা আছে — অ্যাডমিনের সাথে যোগাযোগ করুন।", False
    if flag('is_disabled', 'disabled', 'account_disabled') or user.get('is_active') in (0, False):
        return "অ্যাকাউন্ট নিষ্ক্রিয় করা আছে — অ্যাডমিনের সাথে যোগাযোগ করুন।", False
    if flag('must_change_password', 'force_password_change',
            'password_change_required', 'must_change'):
        return "পাসওয়ার্ড বদলাতে হবে — প্রথম সুযোগে নতুন পাসওয়ার্ড দিন।", True
    return result.get('message'), False



class LoginScreen:
    """
    Modern Login Screen with Security
    আধুনিক লগইন স্ক্রিন
    """

    _remembered_username = ""  # username only, never the password

    def __init__(self, root: tk.Tk, on_login_success: Callable = None):
        """Initialize login screen"""
        self.root = root
        self.on_login_success = on_login_success
        self.user = None
        self.root.title("SmartShop POS - Login")
        self.root.geometry("600x700")
        self.root.resizable(False, False)

        # Apply primary color theme
        self.root.configure(bg=Colors.PRIMARY_DARK)

        # Build UI
        self._build_login_ui()

    def _build_login_ui(self):
        """Build login interface"""

        # Main container
        main_frame = tk.Frame(self.root, bg=Colors.BG_LIGHT)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=40)

        # Header Section
        self._create_header(main_frame)

        # Form Section
        self._create_form_section(main_frame)

        # Developer Credit Footer (LOCKED - IMMUTABLE)
        self._create_developer_footer(main_frame)

    def _create_header(self, parent: tk.Frame):
        """Create header with logo and title"""

        header_frame = tk.Frame(parent, bg=Colors.BG_LIGHTER)
        header_frame.pack(fill=tk.X, pady=(0, 30))

        # Icon
        icon_label = tk.Label(
            header_frame,
            text=Icons.ICON_HOME,
            font=("Arial", 48),
            bg=Colors.BG_LIGHTER,
            fg=Colors.PRIMARY_DARK
        )
        icon_label.pack(pady=10)

        # Title
        title_label = tk.Label(
            header_frame,
            text="SmartShop POS",
            font=("Arial", 28, "bold"),
            bg=Colors.BG_LIGHTER,
            fg=Colors.PRIMARY_DARK
        )
        title_label.pack()

        # Subtitle
        subtitle_label = tk.Label(
            header_frame,
            text="Point of Sale Management System",
            font=("Arial", 11),
            bg=Colors.BG_LIGHTER,
            fg=Colors.TEXT_MEDIUM
        )
        subtitle_label.pack(pady=(0, 5))

        # Version
        version_label = tk.Label(
            header_frame,
            text=f"v{__version__} - Enterprise Edition",
            font=("Arial", 9),
            bg=Colors.BG_LIGHTER,
            fg=Colors.TEXT_LIGHT
        )
        version_label.pack()

    def _create_form_section(self, parent: tk.Frame):
        """Create login form"""

        form_frame = tk.Frame(parent, bg=Colors.BG_LIGHTER)
        form_frame.pack(fill=tk.BOTH, expand=True, pady=20)

        # Username
        tk.Label(
            form_frame,
            text="Username",
            font=("Arial", 11, "bold"),
            bg=Colors.BG_LIGHTER,
            fg=Colors.TEXT_DARK
        ).pack(anchor=tk.W, pady=(0, 5))

        self.username_entry = tk.Entry(
            form_frame,
            font=("Arial", 12),
            width=40,
            bg=Colors.BG_LIGHTER,
            fg=Colors.TEXT_DARK,
            bd=1,
            relief=tk.FLAT
        )
        self.username_entry.pack(fill=tk.X, pady=(0, 15))
        if LoginScreen._remembered_username:
            self.username_entry.insert(0, LoginScreen._remembered_username)
        # password entry intentionally starts empty — never prefilled

        # Add border to entry
        self._add_entry_border(form_frame, self.username_entry)

        # Password
        tk.Label(
            form_frame,
            text="Password",
            font=("Arial", 11, "bold"),
            bg=Colors.BG_LIGHTER,
            fg=Colors.TEXT_DARK
        ).pack(anchor=tk.W, pady=(0, 5))

        password_frame = tk.Frame(form_frame, bg=Colors.BG_LIGHTER)
        password_frame.pack(fill=tk.X, pady=(0, 5))

        self.password_entry = tk.Entry(
            password_frame,
            font=("Arial", 12),
            width=37,
            bg=Colors.BG_LIGHTER,
            fg=Colors.TEXT_DARK,
            bd=1,
            relief=tk.FLAT,
            show="•"
        )
        self.password_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Show/Hide password toggle
        show_password_btn = tk.Button(
            password_frame,
            text="👁",
            font=("Arial", 10),
            bg=Colors.BG_LIGHTER,
            fg=Colors.PRIMARY,
            bd=0,
            cursor="hand2",
            command=self._toggle_password_visibility
        )
        show_password_btn.pack(side=tk.RIGHT, padx=(5, 0))

        # Remember me checkbox
        remember_frame = tk.Frame(form_frame, bg=Colors.BG_LIGHTER)
        remember_frame.pack(fill=tk.X, pady=(0, 20))

        self.remember_var = tk.BooleanVar()
        tk.Checkbutton(
            remember_frame,
            text="Remember me",
            variable=self.remember_var,
            font=("Arial", 10),
            bg=Colors.BG_LIGHTER,
            fg=Colors.TEXT_DARK,
            selectcolor=Colors.PRIMARY,
            activebackground=Colors.BG_LIGHTER,
            activeforeground=Colors.PRIMARY
        ).pack(anchor=tk.W)

        # Forgot password link
        forgot_pwd_btn = tk.Button(
            form_frame,
            text="Forgot Password?",
            font=("Arial", 10),
            bg=Colors.BG_LIGHTER,
            fg=Colors.PRIMARY,
            bd=0,
            cursor="hand2",
            command=self._handle_forgot_password
        )
        forgot_pwd_btn.pack(anchor=tk.E, pady=(0, 20))

        # Login button
        self.login_btn = tk.Button(
            form_frame,
            text=f"{Icons.ICON_LOCK} LOGIN",
            font=("Arial", 12, "bold"),
            bg=Colors.PRIMARY,
            fg=Colors.TEXT_WHITE,
            bd=0,
            cursor="hand2",
            padx=40,
            pady=12,
            command=self._handle_login,
            activebackground=Colors.PRIMARY_LIGHT
        )
        self.login_btn.pack(fill=tk.X, pady=10)

        # Loading indicator (initially hidden)
        self.loading_label = tk.Label(
            form_frame,
            text="",
            font=("Arial", 10),
            bg=Colors.BG_LIGHTER,
            fg=Colors.INFO
        )
        self.loading_label.pack(pady=5)

        # Status/Error message
        self.status_label = tk.Label(
            form_frame,
            text="",
            font=("Arial", 10),
            bg=Colors.BG_LIGHTER,
            fg=Colors.ERROR,
            wraplength=300
        )
        self.status_label.pack(pady=5)

    def _create_developer_footer(self, parent: tk.Frame):
        """
        Create developer credit footer - LOCKED & IMMUTABLE
        ডেভেলপার ক্রেডিট - নিরাপদভাবে লক করা
        """

        # Get locked developer credit
        try:
            developer_credit = DeveloperCreditLock.get_display_credit(1)
        except:
            developer_credit = "© 2026 by Mumain Ahmed Sumon | SmartShop POS"

        footer_frame = tk.Frame(parent, bg=Colors.PRIMARY_DARK)
        footer_frame.pack(fill=tk.X, pady=(20, -20), side=tk.BOTTOM)

        # Developer credit label (READ-ONLY)
        credit_label = tk.Label(
            footer_frame,
            text=developer_credit,
            font=("Arial", 9),
            bg=Colors.PRIMARY_DARK,
            fg=Colors.TEXT_WHITE
        )
        credit_label.pack(side=tk.RIGHT, padx=10, pady=8)

        # Lock icon indicator (CANNOT BE MODIFIED)
        lock_indicator = tk.Label(
            footer_frame,
            text=f"{Icons.ICON_LOCK}",
            font=("Arial", 9),
            bg=Colors.PRIMARY_DARK,
            fg=Colors.WARNING
        )
        lock_indicator.pack(side=tk.RIGHT, padx=2)

    def _add_entry_border(self, parent: tk.Frame, entry: tk.Entry):
        """Add visual border to entry field"""
        # Placeholder implementation - in real Tkinter this would be done with styling
        pass

    def _toggle_password_visibility(self):
        """Toggle password visibility"""
        if self.password_entry.cget("show") == "•":
            self.password_entry.config(show="")
        else:
            self.password_entry.config(show="•")

    def _handle_login(self):
        """Handle login button click"""
        username = self.username_entry.get().strip()
        password = self.password_entry.get()
        self.password_entry.delete(0, tk.END)  # never keep typed password
        # Remember-me stores the username only (in-process), never password
        LoginScreen._remembered_username = username if self.remember_var.get() else ""

        if not username or not password:
            self.status_label.config(text="❌ Username and password required")
            return

        # Real authentication against the local user database
        self._show_loading(True)
        self.login_btn.config(state=tk.DISABLED)

        # Login in background thread
        thread = threading.Thread(
            target=self._perform_login,
            args=(username, password)
        )
        thread.daemon = True
        thread.start()

    def _perform_login(self, username: str, password: str):
        """Authenticate with the real local login manager (no mock auth)."""
        try:
            from auth.login import get_login_manager
            login = getattr(get_login_manager(), 'login', None)
            if not callable(login):
                result = {'success': False,
                          'message': 'সংযোগ বাকি / pending — লগইন সার্ভিস সংযুক্ত হয়নি।'}
            else:
                result = login(username, password)
        except Exception:
            result = {'success': False, 'message': 'লগইন করা যায়নি'}
        if not isinstance(result, dict):
            result = {'success': False, 'message': 'লগইন করা যায়নি'}
        message, must_change = _login_status_message(result)
        if result.get('success'):
            self.user = result.get('user')
            note = f" ⚠️ {message}" if (must_change and message) else ""
            self.root.after(0, lambda: self.status_label.config(
                text=f"✅ Login successful! Redirecting...{note}"))
            self.root.after(500, lambda: self._login_success())
        else:
            message = message or 'ভুল ইউজারনেম বা পাসওয়ার্ড'
            def _fail():
                self.status_label.config(text=f"❌ {message}")
                self._show_loading(False)
                self.login_btn.config(state=tk.NORMAL)
            self.root.after(0, _fail)

    def _login_success(self):
        """Handle successful login"""
        if self.on_login_success:
            self.on_login_success()
        self.root.destroy()

    def _show_loading(self, show: bool):
        """Show or hide loading indicator"""
        if show:
            self.loading_label.config(text="🔄 Authenticating...")
        else:
            self.loading_label.config(text="")

    def _handle_forgot_password(self):
        """Handle forgot password"""
        messagebox.showinfo(
            "Forgot Password",
            "Please contact the system administrator to reset your password.\n\n"
            "Developer: Mumain Ahmed Sumon\n"
            "Email: m.a.sumon92@gmail.com\n"
            "Phone: +880-1825-007977"
        )


# For testing
if __name__ == "__main__":
    root = tk.Tk()
    login = LoginScreen(root, on_login_success=lambda: print("Login successful!"))
    root.mainloop()
