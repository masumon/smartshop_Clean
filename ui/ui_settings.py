"""SmartShop POS - Comprehensive Settings Window"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, colorchooser
import settings
import json
import os
from pathlib import Path

# --- Step 4 permission gate -------------------------------------------------
# Sensitive windows accept optional current_user/user_data/actor_id so old
# parent-only calls still open the screen, but a sensitive action with no
# known identity is honestly permission-pending/denied, never silently
# allowed. Checks go through auth.permissions defensively (lazy import,
# fail closed on any error).
def _resolve_actor(current_user=None, user_data=None, actor_id=None):
    """Normalize optional actor identity; unknown identity stays unknown."""
    source = current_user if current_user is not None else user_data
    role = permissions = username = None
    if isinstance(source, bool):
        source = None
    if isinstance(source, int):
        if actor_id is None:
            actor_id = source
    elif isinstance(source, dict):
        if actor_id is None:
            actor_id = source.get('id', source.get('user_id'))
        role = source.get('role_name') or source.get('role')
        permissions = source.get('permissions')
        username = source.get('username')
    elif source is not None:
        if actor_id is None:
            actor_id = getattr(source, 'id', getattr(source, 'user_id', None))
        role = getattr(source, 'role_name', None) or getattr(source, 'role', None)
        permissions = getattr(source, 'permissions', None)
        username = getattr(source, 'username', None)
    if role is not None:
        role = str(getattr(role, 'value', role)).strip() or None
    return {'actor_id': actor_id, 'role': role,
            'permissions': permissions, 'username': username}


def _actor_permission(actor, *permissions):
    """(allowed, identity_pending) for any-of `permissions`; fail closed."""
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


def _require_actor_permission(actor, *permissions):
    """True only when allowed; else show honest pending/denied message."""
    allowed, pending = _actor_permission(actor, *permissions)
    if allowed:
        return True
    needed = ' / '.join(permissions)
    if pending:
        messagebox.showwarning(
            "অনুমতি বাকি / permission pending",
            "অনুমতি বাকি / permission pending — বর্তমান ইউজারের পরিচয় "
            f"পাওয়া যায়নি, তাই এই কাজ করা যাবে না। (প্রয়োজন: {needed})")
    else:
        messagebox.showwarning(
            "অনুমতি নেই / permission denied",
            "অনুমতি নেই / permission denied — এই কাজের অনুমতি আপনার "
            f"নেই। (প্রয়োজন: {needed})")
    return False



# --- Settings persistence (Step 3) ------------------------------------------
# Non-secret settings persist in the DB `settings` table and are loaded back
# into the UI fields and the settings module on open. Secrets are never
# loaded, shown, or saved in plaintext: secret entries stay empty/masked
# (pending = supply via environment), legacy plaintext secret rows are
# ignored on load and scrubbed on save.
_SECRET_MARKERS = ('secret', 'password', 'passwd', 'api_key', 'app_key',
                   'private_key', 'access_token', 'auth_token', 'credential')


def _is_secret_key(key):
    """True for keys whose value must never be shown or stored plaintext."""
    lowered = str(key).lower()
    return any(marker in lowered for marker in _SECRET_MARKERS)


def _parse_bool(value):
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on')


_CATEGORY_PREFIXES = (
    ('shop_', 'shop'), ('company_', 'shop'), ('tin_', 'shop'),
    ('bin_', 'shop'), ('app_developer', 'shop'), ('currency', 'financial'),
    ('tax_', 'financial'), ('enable_tax', 'financial'), ('sms_', 'sms'),
    ('bkash_', 'payment'), ('nagad_', 'payment'), ('rocket_', 'payment'),
    ('payment_', 'payment'), ('smtp_', 'email'), ('email_', 'email'),
    ('ai_', 'ai'), ('cloud_', 'cloud'), ('api_', 'api'), ('jwt_', 'api'),
    ('backup_', 'backup'), ('auto_backup', 'backup'),
    ('feature_', 'features'), ('report_', 'report'), ('theme_', 'ui'),
    ('window_', 'ui'), ('loyalty_', 'loyalty'), ('points_', 'loyalty'),
    ('printer_', 'printer'), ('paper_', 'printer'),
    ('thermal_', 'printer'), ('auto_print', 'printer'),
    ('session_', 'security'), ('max_login', 'security'),
    ('low_stock', 'inventory'), ('out_of_stock', 'inventory'),
    ('stock_', 'inventory'),
)


def _category_for(key):
    for prefix, category in _CATEGORY_PREFIXES:
        if str(key).startswith(prefix):
            return category
    return 'general'


class SettingsWindow:
    def __init__(self, parent, current_user=None, user_data=None, actor_id=None,
                 db_manager=None):
        # Optional actor identity; parent-only calls still open the screen,
        # but settings save / backup / restore then show permission
        # pending/denied instead of silently allowing. db_manager is
        # injectable so tests (or another DB) need not touch the shop DB.
        self.actor = _resolve_actor(current_user, user_data, actor_id)
        self.current_user = current_user if current_user is not None else user_data
        self.actor_id = self.actor['actor_id']
        self._db_manager = db_manager
        self.load_error = None
        self.loaded_settings = {}
        self.window = tk.Toplevel(parent)
        self.window.title("সেটিংস - SmartShop POS")
        self.window.geometry("1200x750")
        try:
            self.window.state('zoomed')  # Maximize window (Windows)
        except tk.TclError:
            pass  # 'zoomed' unsupported on some platforms; geometry stands

        # Store entry widgets for later access
        self.entries = {}
        self.checkboxes = {}
        self.combos = {}

        self.setup_ui()
        self.load_settings()

    def setup_ui(self):
        """Create comprehensive settings UI"""
        # Create main container with scrollbar
        main_frame = ttk.Frame(self.window)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # Header
        header = tk.Frame(main_frame, bg='#2563eb', height=60)
        header.pack(fill=tk.X, pady=(0, 10))
        header.pack_propagate(False)

        tk.Label(header, text="⚙️ সিস্টেম সেটিংস", font=('Arial', 18, 'bold'),
                bg='#2563eb', fg='white').pack(side=tk.LEFT, padx=20, pady=15)

        # Save All button in header
        tk.Button(header, text="💾 সব সংরক্ষণ করুন", font=('Arial', 12, 'bold'),
                 bg='#10b981', fg='white', relief=tk.FLAT, padx=20, pady=8,
                 command=self.save_all_settings).pack(side=tk.RIGHT, padx=20)

        # Create notebook with tabs
        notebook = ttk.Notebook(main_frame)
        notebook.pack(fill=tk.BOTH, expand=True)

        # All Settings Tabs
        tabs = [
            ("🏪 দোকানের তথ্য", self.setup_shop_tab),
            ("👥 ইউজার ম্যানেজমেন্ট", self.setup_user_tab),
            ("💰 আর্থিক সেটিংস", self.setup_financial_tab),
            ("📱 SMS সেটিংস", self.setup_sms_tab),
            ("💳 পেমেন্ট গেটওয়ে", self.setup_payment_tab),
            ("📧 ইমেইল সেটিংস", self.setup_email_tab),
            ("🖨️ প্রিন্টার সেটিংস", self.setup_printer_tab),
            ("🎁 লয়ালটি প্রোগ্রাম", self.setup_loyalty_tab),
            ("📊 ইনভেন্টরি সতর্কতা", self.setup_inventory_tab),
            ("🤖 AI সেটিংস", self.setup_ai_tab),
            ("☁️ ক্লাউড সিঙ্ক", self.setup_cloud_tab),
            ("🌐 API সেটিংস", self.setup_api_tab),
            ("💾 ব্যাকআপ ও রিস্টোর", self.setup_backup_tab),
            ("🎨 থিম ও UI", self.setup_theme_tab),
            ("🔧 ফিচার টগল", self.setup_features_tab),
            ("📝 রিপোর্ট সেটিংস", self.setup_report_tab),
        ]

        for tab_name, setup_func in tabs:
            tab_frame = self.create_scrollable_tab(notebook)
            notebook.add(tab_frame, text=tab_name)
            setup_func(tab_frame.interior)  # Pass the scrollable interior

    def create_scrollable_tab(self, parent):
        """Create a scrollable frame for tab content"""
        # Create a container frame
        container = ttk.Frame(parent)

        # Create canvas and scrollbar
        canvas = tk.Canvas(container, highlightthickness=0)
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Store reference to interior frame
        container.interior = scrollable_frame

        return container

    def setup_shop_tab(self, parent):
        """দোকানের তথ্য ট্যাব"""
        frame = ttk.LabelFrame(parent, text="ব্যবসায়িক তথ্য", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
    
        fields = [
            ("shop_name", "দোকানের নাম:", settings.SHOP_NAME),
            ("shop_address", "ঠিকানা:", settings.SHOP_ADDRESS),
            ("shop_phone", "ফোন:", settings.SHOP_PHONE),
            ("shop_email", "ইমেইল:", settings.SHOP_EMAIL),
            ("company_name", "কোম্পানির নাম:", settings.COMPANY_NAME),
            ("tin_number", "TIN নম্বর:", settings.TIN_NUMBER),
            ("bin_number", "BIN নম্বর:", settings.BIN_NUMBER),
            ("app_developer", "ডেভেলপার:", settings.APP_DEVELOPER),
        ]

        for i, (key, label, value) in enumerate(fields):
            ttk.Label(frame, text=label, font=('Arial', 11, 'bold')).grid(
                row=i, column=0, sticky=tk.W, pady=10, padx=5)
            entry = ttk.Entry(frame, width=50, font=('Arial', 11))
            entry.insert(0, value)
            entry.grid(row=i, column=1, pady=10, padx=5, sticky=tk.EW)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry

        frame.grid_columnconfigure(1, weight=1)

    def setup_user_tab(self, parent):
        """ইউজার ম্যানেজমেন্ট ট্যাব"""
        frame = ttk.LabelFrame(parent, text="ইউজার ম্যানেজমেন্ট সেটিংস", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        ttk.Label(frame, text="ইউজার ম্যানেজমেন্ট মডিউল খুলতে নিচের বাটন ক্লিক করুন",
                 font=('Arial', 11)).pack(pady=20)

        tk.Button(frame, text="👥 ইউজার ম্যানেজমেন্ট খুলুন",
                 font=('Arial', 12, 'bold'), bg='#3b82f6', fg='white',
                 relief=tk.FLAT, padx=30, pady=15,
                 command=self.open_user_management).pack(pady=10)

        # Session settings
        session_frame = ttk.LabelFrame(frame, text="সেশন সেটিংস", padding=15)
        session_frame.pack(fill=tk.X, pady=20)

        settings_list = [
            ("session_timeout", "সেশন টাইমআউট (সেকেন্ড):", settings.SESSION_TIMEOUT),
            ("max_login_attempts", "সর্বোচ্চ লগইন চেষ্টা:", settings.MAX_LOGIN_ATTEMPTS),
        ]

        for i, (key, label, value) in enumerate(settings_list):
            ttk.Label(session_frame, text=label, font=('Arial', 10)).grid(
                row=i, column=0, sticky=tk.W, pady=8, padx=5)
            entry = ttk.Entry(session_frame, width=20, font=('Arial', 10))
            entry.insert(0, str(value))
            entry.grid(row=i, column=1, pady=8, padx=5)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry

    def setup_financial_tab(self, parent):
        """আর্থিক সেটিংস ট্যাব"""
        frame = ttk.LabelFrame(parent, text="আর্থিক ও মুদ্রা সেটিংস", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        fields = [
            ("মুদ্রা চিহ্ন:", "currency_symbol", settings.CURRENCY_SYMBOL),
            ("মুদ্রা কোড:", "currency", settings.CURRENCY),
            ("ডিফল্ট ট্যাক্স রেট (%):", "tax_rate", str(settings.TAX_RATE)),
        ]

        for i, (label, key, value) in enumerate(fields):
            ttk.Label(frame, text=label, font=('Arial', 11, 'bold')).grid(
                row=i, column=0, sticky=tk.W, pady=10, padx=5)
            entry = ttk.Entry(frame, width=30, font=('Arial', 11))
            entry.insert(0, value)
            entry.grid(row=i, column=1, pady=10, padx=5)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry

        # Tax Enable Checkbox
        self.checkboxes['enable_tax'] = tk.BooleanVar(value=settings.ENABLE_TAX)
        ttk.Checkbutton(frame, text="ট্যাক্স সক্রিয় করুন",
                       variable=self.checkboxes['enable_tax'],
                       style='TCheckbutton').grid(row=len(fields), column=0,
                                                  columnspan=2, sticky=tk.W, pady=10)

    def setup_sms_tab(self, parent):
        """SMS সেটিংস ট্যাব"""
        frame = ttk.LabelFrame(parent, text="SMS কনফিগারেশন", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        # Enable SMS
        self.checkboxes['sms_enabled'] = tk.BooleanVar(value=settings.SMS_ENABLED)
        ttk.Checkbutton(frame, text="✅ SMS সেবা সক্রিয় করুন",
                       variable=self.checkboxes['sms_enabled'],
                       style='TCheckbutton').grid(row=0, column=0,
                                                  columnspan=2, sticky=tk.W, pady=10)

        # SMS Provider
        ttk.Label(frame, text="SMS প্রোভাইডার:", font=('Arial', 11, 'bold')).grid(
            row=1, column=0, sticky=tk.W, pady=10, padx=5)
        self.combos['sms_provider'] = ttk.Combobox(frame, values=['custom', 'twilio'],
                                                   width=28, font=('Arial', 10))
        self.combos['sms_provider'].set(settings.SMS_PROVIDER)
        self.combos['sms_provider'].grid(row=1, column=1, pady=10, padx=5)

        sms_fields = [
            ("sms_api_key", "API কী:", settings.SMS_API_KEY),
            ("sms_api_secret", "API সিক্রেট:", settings.SMS_API_SECRET),
            ("sms_sender_id", "সেন্ডার আইডি:", settings.SMS_SENDER_ID),
        ]

        for i, (key, label, value) in enumerate(sms_fields, start=2):
            ttk.Label(frame, text=label, font=('Arial', 11, 'bold')).grid(
                row=i, column=0, sticky=tk.W, pady=10, padx=5)
            entry = ttk.Entry(frame, width=30, font=('Arial', 10))
            entry.insert(0, value)
            entry.grid(row=i, column=1, pady=10, padx=5)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry

        # Test SMS Button
        tk.Button(frame, text="📱 টেস্ট SMS পাঠান", font=('Arial', 10),
                 bg='#10b981', fg='white', relief=tk.FLAT, padx=15, pady=8,
                 command=self.test_sms).grid(row=len(sms_fields)+2, column=0,
                                            columnspan=2, pady=20)

    def setup_payment_tab(self, parent):
        """পেমেন্ট গেটওয়ে ট্যাব"""
        frame = ttk.LabelFrame(parent, text="পেমেন্ট গেটওয়ে কনফিগারেশন", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        # Enable Payment Gateway
        self.checkboxes['payment_gateway_enabled'] = tk.BooleanVar(
            value=settings.PAYMENT_GATEWAY_ENABLED)
        ttk.Checkbutton(frame, text="✅ পেমেন্ট গেটওয়ে সক্রিয় করুন",
                       variable=self.checkboxes['payment_gateway_enabled']).grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=10)

        # bKash Settings
        bkash_frame = ttk.LabelFrame(frame, text="bKash সেটিংস", padding=15)
        bkash_frame.grid(row=1, column=0, columnspan=2, sticky=tk.EW, pady=10)

        self.checkboxes['bkash_enabled'] = tk.BooleanVar(value=settings.BKASH_ENABLED)
        ttk.Checkbutton(bkash_frame, text="bKash সক্রিয় করুন",
                       variable=self.checkboxes['bkash_enabled']).grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=5)

        bkash_fields = [
            ("bkash_app_key", "App Key:", settings.BKASH_APP_KEY),
            ("bkash_app_secret", "App Secret:", settings.BKASH_APP_SECRET),
            ("bkash_username", "Username:", settings.BKASH_USERNAME),
            ("bkash_password", "Password:", settings.BKASH_PASSWORD),
            ("bkash_base_url", "Base URL:", settings.BKASH_BASE_URL),
        ]

        for i, (key, label, value) in enumerate(bkash_fields, start=1):
            ttk.Label(bkash_frame, text=label, font=('Arial', 9)).grid(
                row=i, column=0, sticky=tk.W, pady=5, padx=5)
            entry = ttk.Entry(bkash_frame, width=40, font=('Arial', 9))
            entry.insert(0, value)
            entry.grid(row=i, column=1, pady=5, padx=5)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry

        # Nagad Settings
        nagad_frame = ttk.LabelFrame(frame, text="Nagad সেটিংস", padding=15)
        nagad_frame.grid(row=2, column=0, columnspan=2, sticky=tk.EW, pady=10)

        self.checkboxes['nagad_enabled'] = tk.BooleanVar(value=settings.NAGAD_ENABLED)
        ttk.Checkbutton(nagad_frame, text="Nagad সক্রিয় করুন",
                       variable=self.checkboxes['nagad_enabled']).grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=5)

        nagad_fields = [
            ("nagad_merchant_id", "Merchant ID:", settings.NAGAD_MERCHANT_ID),
            # settings.py has no NAGAD_MERCHANT_NUMBER; field kept, DB load fills it
            ("nagad_merchant_number", "Merchant Number:",
             getattr(settings, 'NAGAD_MERCHANT_NUMBER', '')),
        ]

        for i, (key, label, value) in enumerate(nagad_fields, start=1):
            ttk.Label(nagad_frame, text=label, font=('Arial', 9)).grid(
                row=i, column=0, sticky=tk.W, pady=5, padx=5)
            entry = ttk.Entry(nagad_frame, width=40, font=('Arial', 9))
            entry.insert(0, value)
            entry.grid(row=i, column=1, pady=5, padx=5)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry

        # Rocket Settings
        rocket_frame = ttk.LabelFrame(frame, text="Rocket সেটিংস", padding=15)
        rocket_frame.grid(row=3, column=0, columnspan=2, sticky=tk.EW, pady=10)

        self.checkboxes['rocket_enabled'] = tk.BooleanVar(value=settings.ROCKET_ENABLED)
        ttk.Checkbutton(rocket_frame, text="Rocket সক্রিয় করুন",
                       variable=self.checkboxes['rocket_enabled']).grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=5)
    
    def setup_email_tab(self, parent):
        """ইমেইল সেটিংস ট্যাব"""
        frame = ttk.LabelFrame(parent, text="ইমেইল কনফিগারেশন", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        self.checkboxes['email_enabled'] = tk.BooleanVar(value=settings.EMAIL_ENABLED)
        ttk.Checkbutton(frame, text="✅ ইমেইল সেবা সক্রিয় করুন",
                       variable=self.checkboxes['email_enabled']).grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=10)

        email_fields = [
            ("smtp_host", "SMTP হোস্ট:", settings.SMTP_HOST),
            ("smtp_port", "SMTP পোর্ট:", str(settings.SMTP_PORT)),
            ("smtp_user", "ইমেইল:", settings.SMTP_USER),
            ("smtp_password", "পাসওয়ার্ড:", settings.SMTP_PASSWORD),
        ]

        for i, (key, label, value) in enumerate(email_fields, start=1):
            ttk.Label(frame, text=label, font=('Arial', 11, 'bold')).grid(
                row=i, column=0, sticky=tk.W, pady=10, padx=5)
            entry = ttk.Entry(frame, width=40, font=('Arial', 10),
                            show='*' if 'password' in key else '')
            entry.insert(0, value)
            entry.grid(row=i, column=1, pady=10, padx=5)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry

        tk.Button(frame, text="📧 টেস্ট ইমেইল পাঠান", font=('Arial', 10),
                 bg='#3b82f6', fg='white', relief=tk.FLAT, padx=15, pady=8,
                 command=self.test_email).grid(row=len(email_fields)+1, column=0,
                                              columnspan=2, pady=20)

    def setup_printer_tab(self, parent):
        """প্রিন্টার সেটিংস ট্যাব"""
        frame = ttk.LabelFrame(parent, text="প্রিন্টার কনফিগারেশন", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        self.checkboxes['thermal_printer_enabled'] = tk.BooleanVar(
            value=settings.THERMAL_PRINTER_ENABLED)
        ttk.Checkbutton(frame, text="✅ থার্মাল প্রিন্টার সক্রিয় করুন",
                       variable=self.checkboxes['thermal_printer_enabled']).grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=10)

        self.checkboxes['auto_print_invoice'] = tk.BooleanVar(
            value=settings.AUTO_PRINT_INVOICE)
        ttk.Checkbutton(frame, text="🖨️ অটো ইনভয়েস প্রিন্ট সক্রিয় করুন",
                       variable=self.checkboxes['auto_print_invoice']).grid(
            row=1, column=0, columnspan=2, sticky=tk.W, pady=10)

        printer_fields = [
            ("printer_name", "প্রিন্টার নাম:", settings.PRINTER_NAME),
            ("paper_width", "পেপার উইথ (mm):", str(settings.PAPER_WIDTH)),
        ]

        for i, (key, label, value) in enumerate(printer_fields, start=2):
            ttk.Label(frame, text=label, font=('Arial', 11, 'bold')).grid(
                row=i, column=0, sticky=tk.W, pady=10, padx=5)
            entry = ttk.Entry(frame, width=30, font=('Arial', 10))
            entry.insert(0, value)
            entry.grid(row=i, column=1, pady=10, padx=5)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry

    def setup_loyalty_tab(self, parent):
        """লয়ালটি প্রোগ্রাম ট্যাব"""
        frame = ttk.LabelFrame(parent, text="লয়ালটি প্রোগ্রাম সেটিংস", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        self.checkboxes['loyalty_enabled'] = tk.BooleanVar(value=settings.LOYALTY_ENABLED)
        ttk.Checkbutton(frame, text="✅ লয়ালটি প্রোগ্রাম সক্রিয় করুন",
                       variable=self.checkboxes['loyalty_enabled']).grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=10)

        loyalty_fields = [
            ("points_per_taka", "প্রতি টাকায় পয়েন্ট:", str(settings.POINTS_PER_TAKA)),
            ("points_redemption_rate", "পয়েন্ট রিডেম্পশন রেট:", str(settings.POINTS_REDEMPTION_RATE)),
        ]

        for i, (key, label, value) in enumerate(loyalty_fields, start=1):
            ttk.Label(frame, text=label, font=('Arial', 11, 'bold')).grid(
                row=i, column=0, sticky=tk.W, pady=10, padx=5)
            entry = ttk.Entry(frame, width=20, font=('Arial', 10))
            entry.insert(0, value)
            entry.grid(row=i, column=1, pady=10, padx=5)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry

    def setup_inventory_tab(self, parent):
        """ইনভেন্টরি সতর্কতা ট্যাব"""
        frame = ttk.LabelFrame(parent, text="স্টক সতর্কতা সেটিংস", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        inventory_fields = [
            ("low_stock_alert", "লো স্টক সতর্কতা:", str(settings.LOW_STOCK_ALERT)),
            ("out_of_stock_alert", "স্টক শেষ সতর্কতা:", str(settings.OUT_OF_STOCK_ALERT)),
            ("stock_expiry_alert_days", "মেয়াদ উত্তীর্ণ সতর্কতা (দিন):",
             str(settings.STOCK_EXPIRY_ALERT_DAYS)),
        ]

        for i, (key, label, value) in enumerate(inventory_fields):
            ttk.Label(frame, text=label, font=('Arial', 11, 'bold')).grid(
                row=i, column=0, sticky=tk.W, pady=10, padx=5)
            entry = ttk.Entry(frame, width=20, font=('Arial', 10))
            entry.insert(0, value)
            entry.grid(row=i, column=1, pady=10, padx=5)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry

    def setup_ai_tab(self, parent):
        """AI সেটিংস ট্যাব"""
        frame = ttk.LabelFrame(parent, text="AI কনফিগারেশন", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        self.checkboxes['ai_enabled'] = tk.BooleanVar(value=settings.AI_ENABLED)
        ttk.Checkbutton(frame, text="✅ AI ফিচার সক্রিয় করুন",
                       variable=self.checkboxes['ai_enabled']).grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=10)

        ttk.Label(frame, text="AI প্রোভাইডার:", font=('Arial', 11, 'bold')).grid(
            row=1, column=0, sticky=tk.W, pady=10, padx=5)
        self.combos['ai_provider'] = ttk.Combobox(frame, values=['openai', 'custom'],
                                                  width=28, font=('Arial', 10))
        self.combos['ai_provider'].set(settings.AI_PROVIDER)
        self.combos['ai_provider'].grid(row=1, column=1, pady=10, padx=5)

        ai_fields = [
            ("ai_api_key", "AI API কী:", settings.AI_API_KEY),
            ("ai_model", "AI মডেল:", settings.AI_MODEL),
        ]

        for i, (key, label, value) in enumerate(ai_fields, start=2):
            ttk.Label(frame, text=label, font=('Arial', 11, 'bold')).grid(
                row=i, column=0, sticky=tk.W, pady=10, padx=5)
            entry = ttk.Entry(frame, width=40, font=('Arial', 10))
            entry.insert(0, value)
            entry.grid(row=i, column=1, pady=10, padx=5)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry

    def setup_cloud_tab(self, parent):
        """ক্লাউড সিঙ্ক ট্যাব"""
        frame = ttk.LabelFrame(parent, text="ক্লাউড সিঙ্ক কনফিগারেশন", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        self.checkboxes['cloud_sync_enabled'] = tk.BooleanVar(
            value=settings.CLOUD_SYNC_ENABLED)
        ttk.Checkbutton(frame, text="✅ ক্লাউড সিঙ্ক সক্রিয় করুন",
                       variable=self.checkboxes['cloud_sync_enabled']).grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=10)

        ttk.Label(frame, text="ক্লাউড প্রোভাইডার:", font=('Arial', 11, 'bold')).grid(
            row=1, column=0, sticky=tk.W, pady=10, padx=5)
        self.combos['cloud_provider'] = ttk.Combobox(frame, values=['aws', 'custom'],
                                                     width=28, font=('Arial', 10))
        self.combos['cloud_provider'].set(settings.CLOUD_PROVIDER)
        self.combos['cloud_provider'].grid(row=1, column=1, pady=10, padx=5)

        cloud_fields = [
            ("cloud_bucket_name", "বাকেট নাম:", settings.CLOUD_BUCKET_NAME),
            ("cloud_region", "রিজিয়ন:", settings.CLOUD_REGION),
        ]

        for i, (key, label, value) in enumerate(cloud_fields, start=2):
            ttk.Label(frame, text=label, font=('Arial', 11, 'bold')).grid(
                row=i, column=0, sticky=tk.W, pady=10, padx=5)
            entry = ttk.Entry(frame, width=40, font=('Arial', 10))
            entry.insert(0, value)
            entry.grid(row=i, column=1, pady=10, padx=5)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry

    def setup_api_tab(self, parent):
        """API সেটিংস ট্যাব"""
        frame = ttk.LabelFrame(parent, text="API কনফিগারেশন", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        self.checkboxes['api_enabled'] = tk.BooleanVar(value=settings.API_ENABLED)
        ttk.Checkbutton(frame, text="✅ REST API সক্রিয় করুন",
                       variable=self.checkboxes['api_enabled']).grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=10)

        api_fields = [
            ("api_host", "API হোস্ট:", settings.API_HOST),
            ("api_port", "API পোর্ট:", str(settings.API_PORT)),
            ("api_secret_key", "API সিক্রেট কী:", settings.API_SECRET_KEY),
            ("jwt_secret_key", "JWT সিক্রেট কী:", settings.JWT_SECRET_KEY),
            ("jwt_expiration", "JWT মেয়াদ (সেকেন্ড):", str(settings.JWT_EXPIRATION)),
        ]

        for i, (key, label, value) in enumerate(api_fields, start=1):
            ttk.Label(frame, text=label, font=('Arial', 11, 'bold')).grid(
                row=i, column=0, sticky=tk.W, pady=10, padx=5)
            entry = ttk.Entry(frame, width=40, font=('Arial', 10))
            entry.insert(0, value)
            entry.grid(row=i, column=1, pady=10, padx=5)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry
    
    def setup_backup_tab(self, parent):
        """ব্যাকআপ ও রিস্টোর ট্যাব"""
        frame = ttk.LabelFrame(parent, text="ব্যাকআপ ম্যানেজমেন্ট", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        # Auto Backup Settings
        self.checkboxes['backup_enabled'] = tk.BooleanVar(value=settings.BACKUP_ENABLED)
        ttk.Checkbutton(frame, text="✅ অটো ব্যাকআপ সক্রিয় করুন",
                       variable=self.checkboxes['backup_enabled']).grid(
            row=0, column=0, columnspan=2, sticky=tk.W, pady=10)

        backup_fields = [
            ("auto_backup_time", "ব্যাকআপ সময় (HH:MM):", settings.AUTO_BACKUP_TIME),
            ("backup_retention_days", "ব্যাকআপ রাখার দিন:", str(settings.BACKUP_RETENTION_DAYS)),
        ]

        for i, (key, label, value) in enumerate(backup_fields, start=1):
            ttk.Label(frame, text=label, font=('Arial', 11, 'bold')).grid(
                row=i, column=0, sticky=tk.W, pady=10, padx=5)
            entry = ttk.Entry(frame, width=20, font=('Arial', 10))
            entry.insert(0, value)
            entry.grid(row=i, column=1, pady=10, padx=5)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry

        # Backup Actions
        action_frame = ttk.LabelFrame(frame, text="ব্যাকআপ অ্যাকশন", padding=15)
        action_frame.grid(row=len(backup_fields)+1, column=0, columnspan=2,
                         sticky=tk.EW, pady=20)

        tk.Button(action_frame, text="💾 এখনই ব্যাকআপ নিন",
                 font=('Arial', 11, 'bold'), bg='#10b981', fg='white',
                 relief=tk.FLAT, padx=20, pady=12,
                 command=self.create_backup).pack(fill=tk.X, pady=5)

        tk.Button(action_frame, text="♻️ ব্যাকআপ রিস্টোর করুন",
                 font=('Arial', 11, 'bold'), bg='#f59e0b', fg='white',
                 relief=tk.FLAT, padx=20, pady=12,
                 command=self.restore_backup).pack(fill=tk.X, pady=5)

        tk.Button(action_frame, text="📁 ব্যাকআপ ফোল্ডার খুলুন",
                 font=('Arial', 11, 'bold'), bg='#3b82f6', fg='white',
                 relief=tk.FLAT, padx=20, pady=12,
                 command=self.open_backup_folder).pack(fill=tk.X, pady=5)

    def setup_theme_tab(self, parent):
        """থিম ও UI ট্যাব"""
        frame = ttk.LabelFrame(parent, text="UI কাস্টমাইজেশন", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        # Window Size
        size_fields = [
            ("window_width", "উইন্ডো প্রস্থ:", str(settings.WINDOW_WIDTH)),
            ("window_height", "উইন্ডো উচ্চতা:", str(settings.WINDOW_HEIGHT)),
        ]

        for i, (key, label, value) in enumerate(size_fields):
            ttk.Label(frame, text=label, font=('Arial', 11, 'bold')).grid(
                row=i, column=0, sticky=tk.W, pady=10, padx=5)
            entry = ttk.Entry(frame, width=20, font=('Arial', 10))
            entry.insert(0, value)
            entry.grid(row=i, column=1, pady=10, padx=5)
            if _is_secret_key(key):
                entry.config(show='*')
                entry.delete(0, tk.END)  # secret pending: never prefilled
            self.entries[key] = entry

        # Theme Colors
        ttk.Label(frame, text="প্রাইমারি কালার:", font=('Arial', 11, 'bold')).grid(
            row=2, column=0, sticky=tk.W, pady=10, padx=5)

        color_frame = tk.Frame(frame)
        color_frame.grid(row=2, column=1, sticky=tk.W, pady=10)

        self.entries['theme_color'] = ttk.Entry(color_frame, width=15, font=('Arial', 10))
        self.entries['theme_color'].insert(0, settings.THEME_COLOR)
        self.entries['theme_color'].pack(side=tk.LEFT, padx=(0, 10))

        tk.Button(color_frame, text="🎨 রং নির্বাচন করুন",
                 font=('Arial', 9), bg='#6b7280', fg='white',
                 relief=tk.FLAT, padx=10, pady=5,
                 command=lambda: self.choose_color('theme_color')).pack(side=tk.LEFT)

    def setup_features_tab(self, parent):
        """ফিচার টগল ট্যাব"""
        frame = ttk.LabelFrame(parent, text="ফিচার সক্রিয় / নিষ্ক্রিয় করুন", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        ttk.Label(frame, text="নিচের ফিচারগুলো সক্রিয় বা নিষ্ক্রিয় করুন:",
                 font=('Arial', 11, 'bold')).grid(row=0, column=0, columnspan=2,
                                                  sticky=tk.W, pady=(0, 20))

        features = [
            ("quotation", "📋 Quotation (উদ্ধৃতি)"),
            ("warranty", "🛡️ Warranty (ওয়ারেন্টি)"),
            ("loyalty", "🎁 Loyalty Program (লয়ালটি)"),
            ("service", "🔧 Service/Repair (সার্ভিস)"),
            ("expense", "💰 Expense Tracking (খরচ)"),
            ("sms", "📱 SMS Module (এসএমএস)"),
            ("ai", "🤖 AI Features (AI)"),
            ("cloud_sync", "☁️ Cloud Sync (ক্লাউড সিঙ্ক)"),
            ("mobile_app", "📱 Mobile App (মোবাইল অ্যাপ)"),
            ("web_dashboard", "🌐 Web Dashboard (ওয়েব ড্যাশবোর্ড)"),
            ("online_orders", "🛒 Online Orders (অনলাইন অর্ডার)"),
            ("payment_gateway", "💳 Payment Gateway (পেমেন্ট গেটওয়ে)"),
        ]

        for i, (key, label) in enumerate(features):
            feature_key = f'feature_{key}'
            self.checkboxes[feature_key] = tk.BooleanVar(
                value=settings.FEATURES.get(key, False))
            ttk.Checkbutton(frame, text=label,
                           variable=self.checkboxes[feature_key],
                           style='TCheckbutton').grid(row=i+1, column=0,
                                                       sticky=tk.W, pady=8)

    def setup_report_tab(self, parent):
        """রিপোর্ট সেটিংস ট্যাব"""
        frame = ttk.LabelFrame(parent, text="রিপোর্ট কনফিগারেশন", padding=20)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        ttk.Label(frame, text="ডিফল্ট রিপোর্ট ফরম্যাট:", font=('Arial', 11, 'bold')).grid(
            row=0, column=0, sticky=tk.W, pady=10, padx=5)
        self.combos['report_default_format'] = ttk.Combobox(
            frame, values=['pdf', 'excel'], width=28, font=('Arial', 10))
        self.combos['report_default_format'].set(settings.REPORT_DEFAULT_FORMAT)
        self.combos['report_default_format'].grid(row=0, column=1, pady=10, padx=5)

        # Logo path
        ttk.Label(frame, text="কোম্পানি লোগো:", font=('Arial', 11, 'bold')).grid(
            row=1, column=0, sticky=tk.W, pady=10, padx=5)

        logo_frame = tk.Frame(frame)
        logo_frame.grid(row=1, column=1, sticky=tk.EW, pady=10)

        self.entries['report_logo_path'] = ttk.Entry(logo_frame, width=35,
                                                     font=('Arial', 9))
        self.entries['report_logo_path'].insert(0, str(settings.REPORT_LOGO_PATH))
        self.entries['report_logo_path'].pack(side=tk.LEFT, padx=(0, 10))

        tk.Button(logo_frame, text="📂 Browse", font=('Arial', 8),
                 bg='#6b7280', fg='white', relief=tk.FLAT, padx=10, pady=5,
                 command=self.browse_logo).pack(side=tk.LEFT)
    
    # ==================== Helper Methods ====================

    def _get_db(self):
        if getattr(self, '_db_manager', None) is not None:
            return self._db_manager
        from db import get_db_manager
        return get_db_manager()

    def _settings_schema(self, db):
        """(key_col, value_col, columns) for the settings table.

        Defensive across schema variants in this repo: simple
        (key, value, updated_at), v3 (key, value, category, description,
        timestamps) and security/settings_db (category NOT NULL, key,
        value, type, locked, description, timestamps) -- plus
        setting_key/setting_value style aliases. Creates a compatible
        superset table when missing, and adds a missing key/value column
        to a partial legacy table instead of failing.
        """
        rows = db.fetch_all("PRAGMA table_info(settings)") or []
        if not rows:
            db.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL DEFAULT 'general',
                    key TEXT UNIQUE NOT NULL,
                    value TEXT,
                    type TEXT DEFAULT 'string',
                    locked INTEGER DEFAULT 0,
                    description TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            rows = db.fetch_all("PRAGMA table_info(settings)") or []
        columns = {str(row['name']).lower(): row for row in rows}
        key_col = next((c for c in ('key', 'setting_key', 'name', 'config_key')
                        if c in columns), None)
        value_col = next((c for c in ('value', 'setting_value', 'config_value')
                          if c in columns), None)
        altered = False
        if key_col is None:
            db.execute('ALTER TABLE settings ADD COLUMN "key" TEXT')
            key_col, altered = 'key', True
        if value_col is None:
            db.execute('ALTER TABLE settings ADD COLUMN "value" TEXT')
            value_col, altered = 'value', True
        if altered:
            rows = db.fetch_all("PRAGMA table_info(settings)") or []
            columns = {str(row['name']).lower(): row for row in rows}
        return key_col, value_col, columns

    def _apply_to_module(self, key, value):
        """Mirror one saved non-secret value into the settings module."""
        if _is_secret_key(key):
            return
        if key.startswith('feature_'):
            features = getattr(settings, 'FEATURES', None)
            if isinstance(features, dict):
                features[key[len('feature_'):]] = _parse_bool(value)
            return
        attr = key.upper()
        if not hasattr(settings, attr):
            return
        current = getattr(settings, attr)
        try:
            if isinstance(current, bool):
                coerced = _parse_bool(value)
            elif isinstance(current, int):
                coerced = int(float(value))
            elif isinstance(current, float):
                coerced = float(value)
            elif isinstance(current, Path):
                coerced = Path(str(value))
            else:
                coerced = str(value)
        except (TypeError, ValueError):
            return  # UI keeps the saved text; module keeps its old value
        setattr(settings, attr, coerced)

    def _collect_values(self):
        """All non-secret UI values as strings, keyed like the DB rows."""
        values = {}
        for key, entry in self.entries.items():
            if not _is_secret_key(key):
                values[key] = entry.get()
        for key, var in self.checkboxes.items():
            if not _is_secret_key(key):
                values[key] = str(bool(var.get()))
        for key, combo in self.combos.items():
            if not _is_secret_key(key):
                values[key] = combo.get()
        return values

    def load_settings(self):
        """Load saved non-secret settings from DB into fields + module.

        Runs on open (after tab setup). Secret entries are cleared/masked
        and any legacy plaintext secret row is ignored. A DB failure keeps
        the module defaults and records self.load_error instead of
        blocking the window. Returns the loaded {key: value} dict.
        """
        for key, entry in self.entries.items():
            if _is_secret_key(key):
                try:
                    entry.config(show='*')
                    entry.delete(0, tk.END)
                except Exception:
                    pass
        self.load_error = None
        try:
            db = self._get_db()
            key_col, value_col, _columns = self._settings_schema(db)
            rows = db.fetch_all(
                f'SELECT "{key_col}" AS k, "{value_col}" AS v FROM settings'
            ) or []
        except Exception as exc:
            self.load_error = str(exc)
            self.loaded_settings = {}
            return {}
        loaded = {}
        for row in rows:
            key, value = row.get('k'), row.get('v')
            if key is None or value is None:
                continue
            key, value = str(key), str(value)
            if _is_secret_key(key):
                continue  # never load/show a stored secret
            loaded[key] = value
            if key in self.entries:
                entry = self.entries[key]
                entry.delete(0, tk.END)
                entry.insert(0, value)
            if key in self.checkboxes:
                self.checkboxes[key].set(_parse_bool(value))
            if key in self.combos:
                self.combos[key].set(value)
            self._apply_to_module(key, value)
        self.loaded_settings = loaded
        return loaded

    def save_all_settings(self):
        """Save all settings to database (manage_settings)"""
        if not _require_actor_permission(self.actor, 'manage_settings'):
            return
        try:
            # Update settings module
            self.update_settings_module()

            # Save to database if settings table exists
            self.save_to_database()

            # Reload from DB so the screen shows exactly what persisted
            # (and any typed secret is cleared back to masked/pending).
            self.load_settings()

            messagebox.showwarning("আংশিক সংরক্ষণ", "শুধু গোপন নয় এমন সেটিংস ডাটাবেসে রাখা হয়েছে।\n"
                              "গোপন কী/পাসওয়ার্ড সংরক্ষণ করা হয়নি; সেগুলো environment-এ দিতে হবে।")
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"সেটিংস সংরক্ষণে সমস্যা:\n{str(e)}")

    def update_settings_module(self):
        """Mirror non-secret UI values into the settings module.

        The DB (save_to_database) is the persistence layer; settings.py
        itself is not rewritten. (manage_settings required)
        """
        allowed, pending = _actor_permission(self.actor, 'manage_settings')
        if not allowed:
            raise PermissionError(
                'permission pending: current user identity unknown'
                if pending else 'permission denied: manage_settings required')
        for key, value in self._collect_values().items():
            self._apply_to_module(key, value)

    def save_to_database(self):
        """Persist non-secret settings to the DB settings table.

        Upserts by key across schema variants (see _settings_schema),
        fills NOT NULL columns a variant requires (e.g. category), and
        scrubs any legacy plaintext secret rows. Returns saved values.
        (manage_settings required)
        """
        allowed, pending = _actor_permission(self.actor, 'manage_settings')
        if not allowed:
            raise PermissionError(
                'permission pending: current user identity unknown'
                if pending else 'permission denied: manage_settings required')
        db = self._get_db()
        key_col, value_col, columns = self._settings_schema(db)

        select_sql = f'SELECT "{key_col}" AS k'
        if 'category' in columns:
            select_sql += ', "category" AS cat'
        existing = {}
        for row in db.fetch_all(select_sql + ' FROM settings') or []:
            if row.get('k') is not None:
                existing[str(row['k'])] = row.get('cat')

        # Secrets are never stored plaintext; remove legacy rows if any.
        for key in [k for k in existing if _is_secret_key(k)]:
            db.execute(f'DELETE FROM settings WHERE "{key_col}" = ?', (key,))
            del existing[key]

        values = self._collect_values()
        for key, value in values.items():
            type_name = 'boolean' if key in self.checkboxes else 'string'
            if key in existing:
                sets = [f'"{value_col}" = ?']
                params = [value]
                if 'category' in columns and not existing[key]:
                    sets.append('"category" = ?')
                    params.append(_category_for(key))
                if 'type' in columns:
                    sets.append('"type" = ?')
                    params.append(type_name)
                if 'updated_at' in columns:
                    sets.append('"updated_at" = CURRENT_TIMESTAMP')
                params.append(key)
                db.execute(
                    f'UPDATE settings SET {", ".join(sets)} '
                    f'WHERE "{key_col}" = ?', tuple(params))
            else:
                insert = {key_col: key, value_col: value}
                if 'category' in columns:
                    insert['category'] = _category_for(key)
                if 'type' in columns:
                    insert['type'] = type_name
                for name, info in columns.items():
                    if name in insert or name in ('created_at', 'updated_at'):
                        continue
                    if info.get('pk'):
                        continue
                    if info.get('notnull') and info.get('dflt_value') is None:
                        col_type = str(info.get('type') or '').upper()
                        insert[name] = 0 if any(
                            t in col_type
                            for t in ('INT', 'REAL', 'NUM', 'BOOL')) else ''
                names = list(insert)
                placeholders = ['?'] * len(names)
                for stamp in ('created_at', 'updated_at'):
                    if stamp in columns:
                        names.append(stamp)
                        placeholders.append('CURRENT_TIMESTAMP')
                db.execute(
                    'INSERT INTO settings ({}) VALUES ({})'.format(
                        ', '.join(f'"{n}"' for n in names),
                        ', '.join(placeholders)),
                    tuple(insert[n] for n in names if n in insert))
        return values

    def open_user_management(self):
        """Open User Management Window"""
        try:
            from ui.ui_user_management import UserManagementWindow
            UserManagementWindow(self.window, current_user=self.current_user,
                                 actor_id=self.actor_id)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"ইউজার ম্যানেজমেন্ট খুলতে সমস্যা:\n{str(e)}")

    def test_sms(self):
        """Test SMS Configuration"""
        messagebox.showinfo("SMS টেস্ট", "SMS টেস্ট ফিচার শীঘ্রই যুক্ত হবে")

    def test_email(self):
        """Test Email Configuration"""
        messagebox.showinfo("ইমেইল টেস্ট", "ইমেইল টেস্ট ফিচার শীঘ্রই যুক্ত হবে")

    def choose_color(self, entry_key):
        """Open color picker"""
        color = colorchooser.askcolor(title="রং নির্বাচন করুন")
        if color[1]:  # Returns (rgb_tuple, hex_string)
            self.entries[entry_key].delete(0, tk.END)
            self.entries[entry_key].insert(0, color[1])

    def browse_logo(self):
        """Browse for logo file"""
        filename = filedialog.askopenfilename(
            title="লোগো নির্বাচন করুন",
            filetypes=[("Image files", "*.png *.jpg *.jpeg *.gif *.bmp"), ("All files", "*.*")]
        )
        if filename:
            self.entries['report_logo_path'].delete(0, tk.END)
            self.entries['report_logo_path'].insert(0, filename)

    def create_backup(self):
        """Create database backup (manage_backup required)"""
        if not _require_actor_permission(self.actor, 'manage_backup'):
            return
        try:
            from backup_module.backup import BackupManager
            manager = BackupManager()
            result = manager.create_backup()
            if result.get('success', False):
                messagebox.showinfo("ব্যাকআপ সফল",
                                  f"ব্যাকআপ সফলভাবে তৈরি হয়েছে!\n\n"
                                  f"ফাইল: {result.get('backup_file', '')}")
            else:
                messagebox.showerror("ব্যাকআপ ব্যর্থ", "ব্যাকআপ তৈরি করতে ব্যর্থ হয়েছে")
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"ব্যাকআপ তৈরিতে সমস্যা:\n{str(e)}")

    def restore_backup(self):
        """Restore database from backup (manage_backup required)"""
        if not _require_actor_permission(self.actor, 'manage_backup'):
            return
        backup_file = filedialog.askopenfilename(
            title="ব্যাকআপ ফাইল নির্বাচন করুন",
            initialdir=settings.BACKUP_PATH,
            filetypes=[("Database files", "*.db"), ("All files", "*.*")]
        )

        if backup_file:
            confirm = messagebox.askyesno("নিশ্চিত করুন",
                                         "আপনি কি নিশ্চিত যে আপনি এই ব্যাকআপ রিস্টোর করতে চান?\n\n"
                                         "সতর্কতা: বর্তমান ডেটা প্রতিস্থাপিত হবে!")
            if confirm:
                try:
                    from backup_module.backup import BackupManager
                    manager = BackupManager()
                    result = manager.restore_backup(backup_file)
                    if result.get('success', False):
                        messagebox.showinfo("রিস্টোর সফল",
                                          "ব্যাকআপ সফলভাবে রিস্টোর হয়েছে!\n\n"
                                          "অ্যাপ্লিকেশন রিস্টার্ট করুন।")
                    else:
                        messagebox.showerror("রিস্টোর ব্যর্থ", "ব্যাকআপ রিস্টোর করতে ব্যর্থ হয়েছে")
                except Exception as e:
                    messagebox.showerror("ত্রুটি", f"ব্যাকআপ রিস্টোরে সমস্যা:\n{str(e)}")

    def open_backup_folder(self):
        """Open backup folder in file explorer"""
        backup_path = settings.BACKUP_PATH
        if os.path.exists(backup_path):
            if os.name == 'nt':  # Windows
                os.startfile(backup_path)
            elif os.name == 'posix':  # macOS, Linux
                os.system(f'open "{backup_path}"' if 'darwin' in os.sys.platform
                         else f'xdg-open "{backup_path}"')
        else:
            messagebox.showwarning("সতর্কতা", "ব্যাকআপ ফোল্ডার পাওয়া যায়নি")
