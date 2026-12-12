"""SmartShop POS - Payment Gateway Module UI"""
import tkinter as tk
from tkinter import ttk, messagebox
from payment_gateway.gateway_core import get_gateway_manager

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


class PaymentGatewayWindow:
    """পেমেন্ট গেটওয়ে ম্যানেজমেন্ট উইন্ডো"""
    def __init__(self, parent, current_user=None, user_data=None, actor_id=None):
        # Optional actor identity; parent-only calls still open the screen,
        # but payment settings save then shows permission pending/denied.
        self.actor = _resolve_actor(current_user, user_data, actor_id)
        self.current_user = current_user if current_user is not None else user_data
        self.actor_id = self.actor['actor_id']
        # Check if parent is a Tk window or a Frame
        if isinstance(parent, tk.Toplevel) or isinstance(parent, tk.Tk):
            self.window = parent
            self.is_standalone = False
        else:
            # Parent is a frame, create inside it
            self.window = parent
            self.is_standalone = False
        
        if isinstance(parent, (tk.Toplevel, tk.Tk)):
            self.window.title("💳 পেমেন্ট গেটওয়ে")
            self.window.geometry("1200x700")
        
        self.gateway = get_gateway_manager()
        self.setup_ui()
        self.load_gateways()
    
    def setup_ui(self):
        """UI সেটআপ"""
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Title
        tk.Label(main_frame, text="💳 পেমেন্ট গেটওয়ে সেটআপ এবং পরিচালনা", font=('Arial', 18, 'bold'), fg='#2563eb').pack(pady=10)
        
        # Gateway list frame
        list_frame = ttk.LabelFrame(main_frame, text="সক্রিয় পেমেন্ট গেটওয়ে", padding=10)
        list_frame.pack(fill=tk.BOTH, expand=True, pady=10)
        
        # Create tabs for each gateway
        notebook = ttk.Notebook(list_frame)
        notebook.pack(fill=tk.BOTH, expand=True)
        
        gateways_info = [
            ("bKash", "সংযোগ বাকি", "মার্চেন্ট কী: সংযোগ বাকি"),
            ("Nagad", "সংযোগ বাকি", "মার্চেন্ট কী: সংযোগ বাকি"),
            ("Rocket", "সংযোগ বাকি", "মার্চেন্ট কী: সংযোগ বাকি"),
            ("Stripe", "সংযোগ বাকি", "সাবস্ক্রিপশন কী: সংযোগ বাকি"),
        ]
        
        for name, phone, key_info in gateways_info:
            self.setup_gateway_tab(notebook, name, phone, key_info)
        
        # Settings frame
        settings_frame = ttk.LabelFrame(main_frame, text="পেমেন্ট সেটিংস", padding=10)
        settings_frame.pack(fill=tk.X, pady=10)
        
        # Enable/Disable gateways
        ttk.Checkbutton(settings_frame, text="bKash সক্রিয় করুন").pack(anchor=tk.W, pady=5)
        ttk.Checkbutton(settings_frame, text="Nagad সক্রিয় করুন").pack(anchor=tk.W, pady=5)
        ttk.Checkbutton(settings_frame, text="Rocket সক্রিয় করুন").pack(anchor=tk.W, pady=5)
        ttk.Checkbutton(settings_frame, text="Stripe সক্রিয় করুন").pack(anchor=tk.W, pady=5)
        ttk.Checkbutton(settings_frame, text="নগদ পেমেন্ট সক্রিয় করুন").pack(anchor=tk.W, pady=5)
        
        # Button frame
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=10)
        ttk.Button(btn_frame, text="পরীক্ষা সংযোগ", command=self.test_connection).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="সেটিংস সংরক্ষণ", command=self.save_settings).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="লেনদেন ইতিহাস", command=self.show_transactions).pack(side=tk.LEFT, padx=5)
    
    def setup_gateway_tab(self, notebook, name, phone, key_info):
        """প্রতিটি গেটওয়ের জন্য ট্যাব তৈরি করুন"""
        frame = ttk.Frame(notebook)
        notebook.add(frame, text=f"{name}")
        
        content = ttk.Frame(frame, padding=20)
        content.pack(fill=tk.BOTH, expand=True)
        
        # Gateway info
        ttk.Label(content, text=f"{name} পেমেন্ট গেটওয়ে", font=('Arial', 12, 'bold')).pack(anchor=tk.W, pady=(0, 20))
        
        # Phone/Account
        ttk.Label(content, text=f"অ্যাকাউন্ট: {phone}").pack(anchor=tk.W, pady=5)
        
        # Key info
        ttk.Label(content, text=key_info).pack(anchor=tk.W, pady=5)
        
        # Config button
        ttk.Button(content, text=f"{name} কনফিগার করুন", command=lambda: self.configure_gateway(name)).pack(anchor=tk.W, pady=10)
        
        # Status
        ttk.Label(content, text="অবস্থা: সংযোগ বাকি", foreground="orange").pack(anchor=tk.W, pady=5)
        
        # Recent transactions
        ttk.Label(content, text="সাম্প্রতিক লেনদেন:", font=('Arial', 10, 'bold')).pack(anchor=tk.W, pady=(20, 10))
        
        tree = ttk.Treeview(content, columns=('amount', 'status', 'time'), show='headings', height=5)
        tree.heading('amount', text='পরিমাণ')
        tree.heading('status', text='অবস্থা')
        tree.heading('time', text='সময়')
        tree.pack(fill=tk.BOTH, expand=True)
        
        # No transactions: gateway connection pending
    
    def load_gateways(self):
        """গেটওয়ে লোড করুন"""
        try:
            gateways = self.gateway.get_all_gateways()
            # Update UI with gateway info
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"গেটওয়ে লোড ব্যর্থ: {str(e)}")
    
    def configure_gateway(self, name):
        """গেটওয়ে কনফিগার করুন"""
        config_window = tk.Toplevel(self.window)
        config_window.title(f"{name} কনফিগারেশন")
        config_window.geometry("500x400")
        
        frame = ttk.Frame(config_window, padding=20)
        frame.pack(fill=tk.BOTH, expand=True)
        
        ttk.Label(frame, text=f"{name} কনফিগার করুন", font=('Arial', 12, 'bold')).pack(pady=(0, 20))
        
        # API Key
        ttk.Label(frame, text="API কী:").pack(anchor=tk.W, pady=(10, 5))
        api_key = ttk.Entry(frame, width=40, show="*")
        api_key.pack(fill=tk.X, pady=5)
        
        # Secret Key
        ttk.Label(frame, text="সিক্রেট কী:").pack(anchor=tk.W, pady=(10, 5))
        secret_key = ttk.Entry(frame, width=40, show="*")
        secret_key.pack(fill=tk.X, pady=5)
        
        # Merchant ID
        ttk.Label(frame, text="মার্চেন্ট ID:").pack(anchor=tk.W, pady=(10, 5))
        merchant_id = ttk.Entry(frame, width=40)
        merchant_id.pack(fill=tk.X, pady=5)
        
        # Test mode
        test_mode_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(frame, text="পরীক্ষা মোড", variable=test_mode_var).pack(anchor=tk.W, pady=10)
        
        # Buttons
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, pady=20)
        ttk.Button(btn_frame, text="সংরক্ষণ", command=lambda: self.save_gateway_config(name)).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বাতিল", command=config_window.destroy).pack(side=tk.LEFT, padx=5)
    
    def test_connection(self):
        """সংযোগ পরীক্ষা করুন"""
        try:
            result = self.gateway.test_connection()
            if result:
                messagebox.showwarning("সংযোগ বাকি", "পেমেন্ট গেটওয়ে এখনো যুক্ত হয়নি")
            else:
                messagebox.showwarning("সতর্কতা", "কিছু গেটওয়ে সংযোগ ব্যর্থ")
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"পরীক্ষা ব্যর্থ: {str(e)}")
    
    def save_gateway_config(self, name):
        """গেটওয়ে কনফিগারেশন সংরক্ষণ (manage_settings required)"""
        if not _require_actor_permission(self.actor, 'manage_settings'):
            return
        messagebox.showwarning("সংযোগ বাকি", "পেমেন্ট গেটওয়ে এখনো যুক্ত হয়নি; কনফিগারেশন সংরক্ষিত হয়নি")

    def save_settings(self):
        """সেটিংস সংরক্ষণ করুন (manage_settings required)"""
        if not _require_actor_permission(self.actor, 'manage_settings'):
            return
        messagebox.showwarning("সংযোগ বাকি", "পেমেন্ট গেটওয়ে এখনো যুক্ত হয়নি; সেটিংস সংরক্ষিত হয়নি")
    
    def show_transactions(self):
        """লেনদেন ইতিহাস দেখান"""
        trans_window = tk.Toplevel(self.window)
        trans_window.title("লেনদেন ইতিহাস")
        trans_window.geometry("900x600")
        
        frame = ttk.Frame(trans_window, padding=10)
        frame.pack(fill=tk.BOTH, expand=True)
        
        # Table
        columns = ('id', 'gateway', 'amount', 'status', 'date')
        tree = ttk.Treeview(frame, columns=columns, show='headings', height=25)
        
        tree.heading('id', text='ID')
        tree.heading('gateway', text='গেটওয়ে')
        tree.heading('amount', text='পরিমাণ')
        tree.heading('status', text='অবস্থা')
        tree.heading('date', text='তারিখ')
        
        tree.column('id', width=50)
        tree.column('gateway', width=100)
        tree.column('amount', width=100)
        tree.column('status', width=100)
        tree.column('date', width=200)
        
        tree.pack(fill=tk.BOTH, expand=True)
        
        # No transactions: gateway connection pending
