"""
SmartShop POS - Professional Dashboard (Refactored)
Base class এর উপর ভিত্তি করে তৈরি
"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime
import sys
sys.path.insert(0, '.')

from ui.ui_base_dashboard import BaseDashboard


class ProfessionalDashboard(BaseDashboard):
    """
    Professional Dashboard Implementation
    Base dashboard থেকে extend করে professional theme implement করে
    """

    def __init__(self, root, user_data):
        """Initialize professional dashboard"""
        super().__init__(
            root,
            user_data,
            title="SmartShop POS - Professional Dashboard"
        )

    def create_menu(self, sidebar):
        """Create professional dashboard menu"""
        # User profile card
        user_card = tk.Frame(sidebar, bg=self.COLORS['sidebar_hover'], height=70)
        user_card.pack(fill=tk.X, padx=10, pady=10)
        user_card.pack_propagate(False)

        user_info = tk.Frame(user_card, bg=self.COLORS['sidebar_hover'])
        user_info.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        user_name = self.user.get('full_name', 'Admin')[:15]
        user_role = self.user.get('role', 'Administrator')[:20]

        tk.Label(
            user_info,
            text=f"Profile: {user_name}",
            font=("Arial", 10, "bold"),
            bg=self.COLORS['sidebar_hover'],
            fg="white"
        ).pack(anchor="w")

        tk.Label(
            user_info,
            text=user_role,
            font=("Arial", 8),
            bg=self.COLORS['sidebar_hover'],
            fg="#cbd5e1"
        ).pack(anchor="w")

        # Menu area
        menu_canvas = tk.Canvas(sidebar, bg=self.COLORS['sidebar'], highlightthickness=0)
        menu_canvas.pack(fill=tk.BOTH, expand=True, padx=5, pady=10)

        menu_frame = tk.Frame(menu_canvas, bg=self.COLORS['sidebar'])
        menu_canvas.create_window((0, 0), window=menu_frame, anchor="nw")

        # Menu items
        menu_items = [
            ("Dashboard", self.load_dashboard_data),
            ("Sales", lambda: self.show_section("Sales")),
            ("Products", lambda: self.show_section("Products")),
            ("Customers", lambda: self.show_section("Customers")),
            ("Reports", lambda: self.show_section("Reports")),
            ("Services", lambda: self.show_section("Services")),
            ("Payments", lambda: self.show_section("Payments")),
            ("AI Assistant", lambda: self.show_section("AI")),
            ("SMS", lambda: self.show_section("SMS")),
            ("Users", lambda: self.show_section("Users")),
            ("Orders", lambda: self.show_section("Orders")),
            ("Cloud Sync", lambda: self.show_section("Cloud")),
            ("Backup", lambda: self.show_section("Backup")),
            ("Settings", lambda: self.show_section("Settings")),
            ("Warranty", lambda: self.show_section("Warranty")),
            ("Expenses", lambda: self.show_section("Expenses")),
            ("Loyalty", lambda: self.show_section("Loyalty")),
        ]

        for menu_text, command in menu_items:
            btn = tk.Button(
                menu_frame,
                text=menu_text,
                command=command,
                font=("Arial", 11),
                bg=self.COLORS['sidebar'],
                fg="white",
                anchor="w",
                padx=15,
                pady=12,
                relief=tk.FLAT,
                bd=0,
                activebackground=self.COLORS['sidebar_hover'],
                activeforeground="white",
                cursor="hand2"
            )
            btn.pack(fill=tk.X, padx=0, pady=2)
            btn.bind(
                "<Enter>",
                lambda e, b=btn: b.config(bg=self.COLORS['sidebar_hover'])
            )
            btn.bind(
                "<Leave>",
                lambda e, b=btn: b.config(bg=self.COLORS['sidebar'])
            )

        menu_frame.update_idletasks()
        menu_canvas.configure(scrollregion=menu_canvas.bbox("all"))

    def load_dashboard_data(self):
        """Load and display dashboard data"""
        # Clear existing content
        for widget in self.content_frame.winfo_children():
            widget.destroy()

        # Dashboard title
        title = tk.Label(
            self.content_frame,
            text="Dashboard Overview",
            font=("Arial", 16, "bold"),
            fg=self.COLORS['text_dark'],
            bg=self.COLORS['main_bg']
        )
        title.pack(fill=tk.X, padx=15, pady=(15, 10))

        # Key metrics
        metrics_frame = tk.Frame(self.content_frame, bg=self.COLORS['main_bg'])
        metrics_frame.pack(fill=tk.X, padx=15, pady=10)

        self.create_metric_card(metrics_frame, "Total Sales", "৳ 0", self.COLORS['primary'])
        self.create_metric_card(metrics_frame, "Products", "0", self.COLORS['success'])
        self.create_metric_card(metrics_frame, "Customers", "0", self.COLORS['warning'])
        self.create_metric_card(metrics_frame, "Orders", "0", self.COLORS['info'])

        # Recent transactions
        def populate_transactions(frame):
            tk.Label(
                frame,
                text="No recent transactions",
                font=("Arial", 11),
                fg=self.COLORS['text_light'],
                bg=self.COLORS['card_bg']
            ).pack(pady=20)

        self.create_card(
            self.content_frame,
            "Recent Transactions",
            populate_transactions
        )

        # Daily summary
        def populate_summary(frame):
            tk.Label(
                frame,
                text="Daily summary data will appear here",
                font=("Arial", 11),
                fg=self.COLORS['text_light'],
                bg=self.COLORS['card_bg']
            ).pack(pady=20)

        self.create_card(
            self.content_frame,
            "Daily Summary",
            populate_summary
        )

    def show_section(self, section_name):
        """Display specific section"""
        for widget in self.content_frame.winfo_children():
            widget.destroy()

        title = tk.Label(
            self.content_frame,
            text=section_name,
            font=("Arial", 16, "bold"),
            fg=self.COLORS['text_dark'],
            bg=self.COLORS['main_bg']
        )
        title.pack(fill=tk.X, padx=15, pady=15)

        content = tk.Label(
            self.content_frame,
            text=f"{section_name} section is under development",
            font=("Arial", 12),
            fg=self.COLORS['text_light'],
            bg=self.COLORS['main_bg']
        )
        content.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)

    def logout(self):
        """Handle logout"""
        if messagebox.askyesno("Logout", "Are you sure you want to logout?"):
            self.root.destroy()
