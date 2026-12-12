"""SmartShop POS - Login Window (Fixed)"""
import tkinter as tk
from tkinter import ttk, messagebox
import os
import sys
sys.path.insert(0, '.')
try:
    from version import __version__ as APP_VERSION
except ImportError:  # run from inside ui/ — version.py is in the repo root
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from version import __version__ as APP_VERSION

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


class LoginWindow:
    def __init__(self, theme=None):
        self.root = tk.Tk()
        self.root.title("SmartShop POS - লগইন (Login)")
        self.user = None  # Store logged in user
        self._password_visible = False

        # Step 11: remembered light/dark theme + responsive size that
        # fits small shop monitors instead of a fixed 1200x700.
        from ui.ui_theme import (apply_ttk_theme, clamped_geometry,
                                 load_theme_preference,
                                 normalize_theme_name, palette_for)
        self.theme_name = (normalize_theme_name(theme) if theme
                           else load_theme_preference())
        self.palette = palette_for(self.theme_name)
        apply_ttk_theme(self.root, self.theme_name)
        self.root.update_idletasks()
        width, height = clamped_geometry(
            self.root.winfo_screenwidth(),
            self.root.winfo_screenheight(), 1200, 700)
        x = max(0, (self.root.winfo_screenwidth() - width) // 2)
        y = max(0, (self.root.winfo_screenheight() - height) // 2)
        self.root.geometry(f'{width}x{height}+{x}+{y}')
        self.root.minsize(min(760, width), min(520, height))

        # Background
        self.root.configure(bg='#0f172a')
        
        self.setup_ui()
    
    def setup_ui(self):
        # Main container
        main_frame = tk.Frame(self.root, bg='#0f172a')
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Left side - Branding
        left_frame = tk.Frame(main_frame, bg='#1e293b', width=500)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=50, pady=50)
        
        # Logo and branding
        brand_frame = tk.Frame(left_frame, bg='#1e293b')
        brand_frame.place(relx=0.5, rely=0.5, anchor='center')
        
        tk.Label(brand_frame, text='🏪', font=('Segoe UI', 120), bg='#1e293b').pack()
        tk.Label(brand_frame, text='SmartShop POS', 
                font=('Segoe UI', 42, 'bold'), fg='white', bg='#1e293b').pack(pady=20)
        tk.Label(brand_frame, text='Professional Point of Sale System', 
                font=('Segoe UI', 16), fg='#94a3b8', bg='#1e293b').pack()
        tk.Label(brand_frame, text=f'Version {APP_VERSION} - Enterprise Edition',
                font=('Segoe UI', 12), fg='#64748b', bg='#1e293b').pack(pady=10)
        
        # Right side - Login form (light/dark aware)
        card_bg = self.palette['card_bg']
        card_fg = self.palette['text_dark']
        card_muted = self.palette['text_light']
        right_frame = tk.Frame(main_frame, bg=card_bg, width=700)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        # Login card
        card_frame = tk.Frame(right_frame, bg=card_bg)
        card_frame.place(relx=0.5, rely=0.5, anchor='center')
        
        # Welcome text
        tk.Label(card_frame, text='স্বাগতম! 👋 Welcome Back!',
                font=('Segoe UI', 30, 'bold'), bg=card_bg, fg=card_fg).pack(pady=(0, 10))
        tk.Label(card_frame, text='নিজের অ্যাকাউন্টে লগইন করুন (Please login to your account)',
                font=('Segoe UI', 13), bg=card_bg, fg=card_muted).pack(pady=(0, 40))
        
        # Username field
        tk.Label(card_frame, text='ইউজারনেম (Username)',
                font=('Segoe UI', 12, 'bold'), bg=card_bg, fg=card_fg).pack(anchor='w')
        self.username_entry = tk.Entry(card_frame, font=('Segoe UI', 14),
                                      width=30, relief='solid', bd=1,
                                      bg=self.palette['input_bg'],
                                      fg=card_fg,
                                      insertbackground=card_fg)
        self.username_entry.pack(pady=(5, 20), ipady=8)
        
        # Password field
        tk.Label(card_frame, text='পাসওয়ার্ড (Password)',
                font=('Segoe UI', 12, 'bold'), bg=card_bg, fg=card_fg).pack(anchor='w')
        self.password_entry = tk.Entry(card_frame, font=('Segoe UI', 14),
                                      width=30, show='•', relief='solid', bd=1,
                                      bg=self.palette['input_bg'],
                                      fg=card_fg,
                                      insertbackground=card_fg)
        self.password_entry.pack(pady=(5, 8), ipady=8)

        # Show/hide password + theme toggle: both real, touch-sized.
        from ui.ui_theme import theme_toggle_label
        toggle_row = tk.Frame(card_frame, bg=card_bg)
        toggle_row.pack(fill='x', pady=(0, 18))
        self.password_toggle = tk.Button(
            toggle_row, text='👁 পাসওয়ার্ড দেখান',
            command=self.toggle_password_visibility, cursor='hand2',
            font=('Segoe UI', 11), relief='flat', padx=10, pady=6,
            bg=self.palette['main_bg'], fg=card_fg)
        self.password_toggle.pack(side=tk.LEFT)
        self.theme_button = tk.Button(
            toggle_row, text=theme_toggle_label(self.theme_name),
            command=self.toggle_theme, cursor='hand2',
            font=('Segoe UI', 11), relief='flat', padx=10, pady=6,
            bg=self.palette['main_bg'], fg=card_fg)
        self.theme_button.pack(side=tk.RIGHT)

        # Login button
        login_btn = tk.Button(card_frame, text='লগইন করুন → (Login to Dashboard)', 
                             font=('Segoe UI', 14, 'bold'), bg='#2563eb', fg='white',
                             width=28, height=2, relief='flat', cursor='hand2',
                             command=self.do_login)
        login_btn.pack(pady=10)
        
        # Info
        info_frame = tk.Frame(card_frame, bg='#eff6ff', relief='solid', bd=1)
        info_frame.pack(pady=20, fill='x')
        tk.Label(info_frame, text='ℹ️ নিজের কর্মী ID ও পাসওয়ার্ড দিয়ে লগইন করুন', 
                font=('Segoe UI', 10), bg='#eff6ff', fg='#1e40af').pack(pady=10)
        
        # Footer
        tk.Label(card_frame, text='© 2026 ABO Enterprise, Sylhet, Bangladesh', 
                font=('Segoe UI', 9), bg=card_bg, fg=card_muted).pack(pady=20)
        
        # Status line (locked/disabled/must-change messages appear here)
        self.status_label = tk.Label(card_frame, text='', font=('Segoe UI', 11),
                                     bg=card_bg, fg='#b91c1c', wraplength=380)
        self.status_label.pack(pady=5)

        # Keyboard: Enter logs in / moves on, Esc clears the password.
        # (password field starts empty — never prefilled)
        self.password_entry.bind('<Return>', lambda e: self.do_login())
        self.username_entry.bind('<Return>', lambda e: self.password_entry.focus_set())
        self.root.bind('<Escape>',
                       lambda e: self.password_entry.delete(0, tk.END))
        self.username_entry.focus_set()

    def toggle_password_visibility(self):
        """👁 show/hide the typed password; returns the new state."""
        self._password_visible = not self._password_visible
        self.password_entry.config(
            show='' if self._password_visible else '•')
        self.password_toggle.config(
            text='🙈 পাসওয়ার্ড লুকান' if self._password_visible
            else '👁 পাসওয়ার্ড দেখান')
        self.password_entry.focus_set()
        return self._password_visible

    def toggle_theme(self):
        """Switch light<->dark, remember it, rebuild the form in place
        (typed username is kept; the password is never kept)."""
        from ui.ui_theme import (apply_ttk_theme, palette_for,
                                 save_theme_preference, toggled_theme)
        username = self.username_entry.get()
        self.theme_name = toggled_theme(self.theme_name)
        save_theme_preference(self.theme_name)
        self.palette = palette_for(self.theme_name)
        apply_ttk_theme(self.root, self.theme_name)
        for widget in self.root.winfo_children():
            widget.destroy()
        self.setup_ui()
        self.username_entry.insert(0, username)
        self.password_entry.focus_set()
        return self.theme_name
    
    def do_login(self):
        """Handle login (defensive against parallel auth changes)"""
        username = self.username_entry.get().strip()
        password = self.password_entry.get()
        self.password_entry.delete(0, tk.END)  # never keep typed password

        if not username or not password:
            self.status_label.config(text="ইউজারনেম ও পাসওয়ার্ড দিন")
            return
        try:
            from auth.login import get_login_manager
            login = getattr(get_login_manager(), 'login', None)
            if not callable(login):
                self.status_label.config(
                    text="সংযোগ বাকি / pending — লগইন সার্ভিস সংযুক্ত হয়নি।")
                return
            result = login(username, password)
        except Exception:
            self.status_label.config(text="লগইন করা যায়নি — আবার চেষ্টা করুন।")
            return
        message, must_change = _login_status_message(result)
        if isinstance(result, dict) and result.get('success'):
            self.user = result.get('user')
            if must_change and message:
                messagebox.showwarning("পাসওয়ার্ড বদলান", message)
            self.root.destroy()  # Close login window
        else:
            self.status_label.config(
                text=message or 'ভুল ইউজারনেম বা পাসওয়ার্ড')
    
    def run(self):
        """Run the login window and return user"""
        self.root.mainloop()
        return self.user
