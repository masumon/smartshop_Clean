"""SmartShop POS - Login Window (Fixed)"""
import tkinter as tk
from tkinter import ttk, messagebox
import sys
sys.path.insert(0, '.')

class LoginWindow:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("SmartShop POS - Login")
        self.root.geometry("1200x700")
        self.user = None  # Store logged in user
        
        # Center window
        self.root.update_idletasks()
        x = (self.root.winfo_screenwidth() // 2) - (1200 // 2)
        y = (self.root.winfo_screenheight() // 2) - (700 // 2)
        self.root.geometry(f'1200x700+{x}+{y}')
        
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
        tk.Label(brand_frame, text='Version 3.0.0 - Enterprise Edition', 
                font=('Segoe UI', 12), fg='#64748b', bg='#1e293b').pack(pady=10)
        
        # Right side - Login form
        right_frame = tk.Frame(main_frame, bg='white', width=700)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        # Login card
        card_frame = tk.Frame(right_frame, bg='white')
        card_frame.place(relx=0.5, rely=0.5, anchor='center')
        
        # Welcome text
        tk.Label(card_frame, text='Welcome Back! 👋', 
                font=('Segoe UI', 32, 'bold'), bg='white', fg='#1e293b').pack(pady=(0, 10))
        tk.Label(card_frame, text='Please login to your account', 
                font=('Segoe UI', 14), bg='white', fg='#64748b').pack(pady=(0, 40))
        
        # Username field
        tk.Label(card_frame, text='Username', 
                font=('Segoe UI', 12, 'bold'), bg='white', fg='#1e293b').pack(anchor='w')
        self.username_entry = tk.Entry(card_frame, font=('Segoe UI', 14), 
                                      width=30, relief='solid', bd=1)
        self.username_entry.pack(pady=(5, 20), ipady=8)
        self.username_entry.insert(0, 'admin')
        
        # Password field
        tk.Label(card_frame, text='Password', 
                font=('Segoe UI', 12, 'bold'), bg='white', fg='#1e293b').pack(anchor='w')
        self.password_entry = tk.Entry(card_frame, font=('Segoe UI', 14), 
                                      width=30, show='•', relief='solid', bd=1)
        self.password_entry.pack(pady=(5, 30), ipady=8)
        self.password_entry.insert(0, 'admin123')
        
        # Login button
        login_btn = tk.Button(card_frame, text='Login to Dashboard →', 
                             font=('Segoe UI', 14, 'bold'), bg='#2563eb', fg='white',
                             width=28, height=2, relief='flat', cursor='hand2',
                             command=self.do_login)
        login_btn.pack(pady=10)
        
        # Info
        info_frame = tk.Frame(card_frame, bg='#eff6ff', relief='solid', bd=1)
        info_frame.pack(pady=20, fill='x')
        tk.Label(info_frame, text='ℹ️ Default: admin / admin123', 
                font=('Segoe UI', 10), bg='#eff6ff', fg='#1e40af').pack(pady=10)
        
        # Footer
        tk.Label(card_frame, text='© 2026 ABO Enterprise, Sylhet, Bangladesh', 
                font=('Segoe UI', 9), bg='white', fg='#94a3b8').pack(pady=20)
        
        # Bind Enter key
        self.password_entry.bind('<Return>', lambda e: self.do_login())
    
    def do_login(self):
        """Handle login"""
        username = self.username_entry.get()
        password = self.password_entry.get()
        
        if not username or not password:
            messagebox.showerror("Error", "Please enter username and password")
            return
        
        try:
            from auth.login import get_login_manager
            auth = get_login_manager()
            result = auth.login(username, password)
            
            if result['success']:
                self.user = result['user']
                self.root.destroy()  # Close login window
            else:
                messagebox.showerror("Login Failed", result.get('message', 'Invalid credentials'))
        except Exception as e:
            messagebox.showerror("Error", f"Login error: {str(e)}")
    
    def run(self):
        """Run the login window and return user"""
        self.root.mainloop()
        return self.user
