"""
SmartShop POS - Analytics Dashboard (Refactored)
Base class এর উপর ভিত্তি করে তৈরি - Light blue theme সহ
"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta
import sys
sys.path.insert(0, '.')

import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
import numpy as np

from ui.ui_base_dashboard import BaseDashboard


class ProfessionalAnalyticsDashboard(BaseDashboard):
    """
    Analytics Dashboard Implementation
    Base dashboard থেকে extend করে analytics-specific features যোগ করে
    Light blue theme সহ
    """

    def __init__(self, root, user_data=None):
        """Initialize analytics dashboard"""
        user_data = user_data or {
            'full_name': 'Admin User',
            'role': 'Administrator'
        }

        super().__init__(
            root,
            user_data,
            title="SmartShop POS - Analytics Dashboard"
        )

    def get_colors(self):
        """Override colors with light blue theme"""
        return {
            'sidebar': '#c9dff0',
            'sidebar_hover': '#b3d9f2',
            'main_bg': '#d4e8f7',
            'card_bg': '#ffffff',
            'primary': '#3b82f6',
            'success': '#10b981',
            'warning': '#f59e0b',
            'danger': '#ef4444',
            'info': '#8b5cf6',
            'text_dark': '#1a1a1a',
            'text_light': '#666666',
            'border': '#d0d7de'
        }

    def create_menu(self, sidebar):
        """Create analytics dashboard menu"""
        # User profile
        user_card = tk.Frame(sidebar, bg=self.COLORS['sidebar_hover'], height=70)
        user_card.pack(fill=tk.X, padx=10, pady=10)
        user_card.pack_propagate(False)

        user_info = tk.Frame(user_card, bg=self.COLORS['sidebar_hover'])
        user_info.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        user_name = self.user.get('full_name', 'Admin')[:15]
        user_role = self.user.get('role', 'Administrator')[:20]

        tk.Label(
            user_info,
            text=f"Analytics: {user_name}",
            font=("Arial", 10, "bold"),
            bg=self.COLORS['sidebar_hover'],
            fg="#1a1a1a"
        ).pack(anchor="w")

        tk.Label(
            user_info,
            text=user_role,
            font=("Arial", 8),
            bg=self.COLORS['sidebar_hover'],
            fg="#666666"
        ).pack(anchor="w")

        # Menu
        menu_canvas = tk.Canvas(sidebar, bg=self.COLORS['sidebar'], highlightthickness=0)
        menu_canvas.pack(fill=tk.BOTH, expand=True, padx=5, pady=10)

        menu_frame = tk.Frame(menu_canvas, bg=self.COLORS['sidebar'])
        menu_canvas.create_window((0, 0), window=menu_frame, anchor="nw")

        # Menu items for analytics
        menu_items = [
            ("Analytics", self.load_dashboard_data),
            ("Sales Analytics", lambda: self.show_analytics("Sales")),
            ("Product Analytics", lambda: self.show_analytics("Products")),
            ("Customer Analytics", lambda: self.show_analytics("Customers")),
            ("Revenue Trends", lambda: self.show_analytics("Revenue")),
            ("Performance", lambda: self.show_analytics("Performance")),
            ("Reports", lambda: self.show_analytics("Reports")),
            ("Inventory", lambda: self.show_analytics("Inventory")),
            ("Payments", lambda: self.show_analytics("Payments")),
        ]

        for menu_text, command in menu_items:
            btn = tk.Button(
                menu_frame,
                text=menu_text,
                command=command,
                font=("Arial", 11),
                bg=self.COLORS['sidebar'],
                fg="#1a1a1a",
                anchor="w",
                padx=15,
                pady=12,
                relief=tk.FLAT,
                bd=0,
                activebackground=self.COLORS['sidebar_hover'],
                activeforeground="#1a1a1a",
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
        """Load and display analytics dashboard"""
        # Clear content
        for widget in self.content_frame.winfo_children():
            widget.destroy()

        # Title
        title = tk.Label(
            self.content_frame,
            text="Analytics Dashboard",
            font=("Arial", 16, "bold"),
            fg=self.COLORS['text_dark'],
            bg=self.COLORS['main_bg']
        )
        title.pack(fill=tk.X, padx=15, pady=(15, 10))

        # Key metrics
        metrics_frame = tk.Frame(self.content_frame, bg=self.COLORS['main_bg'])
        metrics_frame.pack(fill=tk.X, padx=15, pady=10)

        self.create_metric_card(metrics_frame, "Total Revenue", "৳ 0", self.COLORS['primary'])
        self.create_metric_card(metrics_frame, "Avg Order", "৳ 0", self.COLORS['success'])
        self.create_metric_card(metrics_frame, "Transactions", "0", self.COLORS['warning'])
        self.create_metric_card(metrics_frame, "Growth", "0%", self.COLORS['info'])

        # Charts section
        def populate_charts(frame):
            # Create sample chart
            try:
                fig = Figure(figsize=(8, 3), dpi=100)
                ax = fig.add_subplot(111)

                # Sample data
                days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
                sales = [100, 150, 120, 180, 200, 220, 180]

                ax.plot(days, sales, marker='o', linestyle='-', linewidth=2, color='#3b82f6')
                ax.fill_between(range(len(days)), sales, alpha=0.3, color='#3b82f6')
                ax.set_title('Weekly Sales Trend', fontsize=12, fontweight='bold')
                ax.set_ylabel('Sales (Thousands)')
                ax.grid(True, alpha=0.3)

                canvas = FigureCanvasTkAgg(fig, master=frame)
                canvas.draw()
                canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

            except Exception as e:
                tk.Label(
                    frame,
                    text=f"Chart not available: {str(e)}",
                    fg=self.COLORS['text_light']
                ).pack(pady=20)

        self.create_card(
            self.content_frame,
            "Weekly Sales Trend",
            populate_charts
        )

        # Summary stats
        def populate_summary(frame):
            stats_data = [
                ("Total Customers", "0"),
                ("New Customers (Today)", "0"),
                ("Repeat Customers", "0%"),
                ("Average Customer Value", "৳ 0"),
            ]

            for label, value in stats_data:
                row = tk.Frame(frame, bg=self.COLORS['card_bg'])
                row.pack(fill=tk.X, pady=8)

                tk.Label(
                    row,
                    text=label,
                    font=("Arial", 10),
                    fg=self.COLORS['text_light'],
                    bg=self.COLORS['card_bg']
                ).pack(side=tk.LEFT)

                tk.Label(
                    row,
                    text=value,
                    font=("Arial", 12, "bold"),
                    fg=self.COLORS['primary'],
                    bg=self.COLORS['card_bg']
                ).pack(side=tk.RIGHT)

        self.create_card(
            self.content_frame,
            "Customer Statistics",
            populate_summary
        )

    def show_analytics(self, section_name):
        """Display analytics for specific section"""
        for widget in self.content_frame.winfo_children():
            widget.destroy()

        title = tk.Label(
            self.content_frame,
            text=f"{section_name} Analytics",
            font=("Arial", 16, "bold"),
            fg=self.COLORS['text_dark'],
            bg=self.COLORS['main_bg']
        )
        title.pack(fill=tk.X, padx=15, pady=15)

        content = tk.Label(
            self.content_frame,
            text=f"{section_name} analytics visualization coming soon",
            font=("Arial", 12),
            fg=self.COLORS['text_light'],
            bg=self.COLORS['main_bg']
        )
        content.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)

    def get_topbar_title(self):
        """Custom topbar title"""
        return "Analytics Dashboard - Real-time Insights"
