"""
SmartShop POS - Main Dashboard Screen (Screen 2/11)
মূল ড্যাশবোর্ড - KPI, সতর্কতা, দ্রুত ক্রিয়া
Main dashboard with KPIs, alerts, and quick actions
"""

import tkinter as tk
from tkinter import ttk
from typing import Callable, Dict, Any
import datetime

from modern_design import Colors, Typography, Icons, Spacing, ComponentStyles
from security import DeveloperCreditLock


class DashboardScreen:
    """
    Main Dashboard Screen
    মূল ড্যাশবোর্ড স্ক্রিন
    """

    def __init__(self, root: tk.Tk, user_role: str = "admin"):
        """Initialize dashboard screen"""
        self.root = root
        self.user_role = user_role
        self.root.title("SmartShop POS - Dashboard")
        self.root.geometry("1400x800")

        # Configure theme
        self.root.configure(bg=Colors.BG_LIGHT)

        # Build UI
        self._build_dashboard_ui()

    def _build_dashboard_ui(self):
        """Build dashboard interface"""

        # Header
        self._create_header()

        # Main content area
        main_frame = tk.Frame(self.root, bg=Colors.BG_LIGHT)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Sidebar and content
        self._create_sidebar(main_frame)
        self._create_content_area(main_frame)

        # Footer with developer credit
        self._create_footer()

    def _create_header(self):
        """Create top header"""

        header = tk.Frame(self.root, bg=Colors.PRIMARY_DARK, height=60)
        header.pack(fill=tk.X, side=tk.TOP)

        # Logo and title
        title_frame = tk.Frame(header, bg=Colors.PRIMARY_DARK)
        title_frame.pack(side=tk.LEFT, padx=20, pady=10)

        title_label = tk.Label(
            title_frame,
            text=f"{Icons.ICON_DASHBOARD} SmartShop POS",
            font=("Arial", 16, "bold"),
            bg=Colors.PRIMARY_DARK,
            fg=Colors.TEXT_WHITE
        )
        title_label.pack()

        # User info
        user_frame = tk.Frame(header, bg=Colors.PRIMARY_DARK)
        user_frame.pack(side=tk.RIGHT, padx=20, pady=10)

        time_label = tk.Label(
            user_frame,
            text=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            font=("Arial", 10),
            bg=Colors.PRIMARY_DARK,
            fg=Colors.TEXT_WHITE
        )
        time_label.pack(side=tk.LEFT, padx=10)

        user_label = tk.Label(
            user_frame,
            text=f"{Icons.ICON_USER} {self.user_role.upper()}",
            font=("Arial", 10, "bold"),
            bg=Colors.PRIMARY_DARK,
            fg=Colors.SECONDARY
        )
        user_label.pack(side=tk.LEFT)

    def _create_sidebar(self, parent: tk.Frame):
        """Create left sidebar with navigation"""

        sidebar = tk.Frame(parent, bg=Colors.PRIMARY_DARK, width=260)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)

        # Menu items
        menu_items = [
            ("Dashboard", Icons.ICON_DASHBOARD, "dashboard"),
            ("POS", Icons.ICON_SALE, "pos"),
            ("Products", Icons.ICON_PRODUCT, "products"),
            ("Customers", Icons.ICON_CUSTOMER, "customers"),
            ("Expenses", Icons.ICON_EXPENSE, "expenses"),
            ("Service", Icons.ICON_SERVICE, "service"),
            ("Quotations", Icons.ICON_QUOTATION, "quotations"),
            ("Warranty", Icons.ICON_WARRANTY, "warranty"),
            ("Reports", Icons.ICON_REPORT, "reports"),
            ("Settings", Icons.ICON_SETTINGS, "settings"),
        ]

        for label, icon, action in menu_items:
            btn = tk.Button(
                sidebar,
                text=f"{icon}  {label}",
                font=("Arial", 11),
                bg=Colors.PRIMARY_DARK,
                fg=Colors.TEXT_WHITE,
                bd=0,
                padx=20,
                pady=12,
                cursor="hand2",
                activebackground=Colors.PRIMARY,
                activeforeground=Colors.TEXT_WHITE
            )
            btn.pack(fill=tk.X)

        # Logout button at bottom
        logout_btn = tk.Button(
            sidebar,
            text=f"{Icons.ICON_LOGOUT}  Logout",
            font=("Arial", 11, "bold"),
            bg=Colors.ERROR,
            fg=Colors.TEXT_WHITE,
            bd=0,
            padx=20,
            pady=12,
            cursor="hand2",
            activebackground=Colors.WARNING
        )
        logout_btn.pack(fill=tk.X, side=tk.BOTTOM)

    def _create_content_area(self, parent: tk.Frame):
        """Create main content area"""

        content = tk.Frame(parent, bg=Colors.BG_LIGHT)
        content.pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

        # Title
        title_label = tk.Label(
            content,
            text="Dashboard Overview",
            font=("Arial", 20, "bold"),
            bg=Colors.BG_LIGHT,
            fg=Colors.PRIMARY_DARK
        )
        title_label.pack(anchor=tk.W, pady=(0, 20))

        # KPI Cards Row
        self._create_kpi_section(content)

        # Quick Stats
        self._create_quick_stats(content)

        # Recent Activity
        self._create_recent_activity(content)

    def _create_kpi_section(self, parent: tk.Frame):
        """Create KPI cards"""

        kpi_frame = tk.Frame(parent, bg=Colors.BG_LIGHT)
        kpi_frame.pack(fill=tk.X, pady=(0, 20))

        kpis = [
            {"title": "Today Sales", "value": "৳ 25,500", "icon": "💰", "color": Colors.SUCCESS},
            {"title": "Total Revenue", "value": "৳ 2,45,000", "icon": "💵", "color": Colors.PRIMARY},
            {"title": "Customers", "value": "156", "icon": "👥", "color": Colors.SECONDARY},
            {"title": "Products", "value": "234", "icon": "📦", "color": Colors.INFO},
        ]

        for kpi in kpis:
            self._create_kpi_card(kpi_frame, kpi)

    def _create_kpi_card(self, parent: tk.Frame, kpi: Dict[str, str]):
        """Create individual KPI card"""

        card = tk.Frame(parent, bg=Colors.BG_LIGHTER, relief=tk.FLAT, bd=0)
        card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)

        # Icon
        icon_label = tk.Label(
            card,
            text=kpi["icon"],
            font=("Arial", 28),
            bg=Colors.BG_LIGHTER,
            fg=kpi["color"]
        )
        icon_label.pack(pady=(10, 5))

        # Title
        title_label = tk.Label(
            card,
            text=kpi["title"],
            font=("Arial", 10),
            bg=Colors.BG_LIGHTER,
            fg=Colors.TEXT_MEDIUM
        )
        title_label.pack()

        # Value
        value_label = tk.Label(
            card,
            text=kpi["value"],
            font=("Arial", 16, "bold"),
            bg=Colors.BG_LIGHTER,
            fg=kpi["color"]
        )
        value_label.pack(pady=(0, 10))

    def _create_quick_stats(self, parent: tk.Frame):
        """Create quick statistics"""

        stats_frame = tk.Frame(parent, bg=Colors.BG_LIGHTER)
        stats_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 20))

        # Title
        stats_title = tk.Label(
            stats_frame,
            text="Quick Statistics",
            font=("Arial", 14, "bold"),
            bg=Colors.BG_LIGHTER,
            fg=Colors.PRIMARY_DARK
        )
        stats_title.pack(anchor=tk.W, padx=15, pady=10)

        # Stats grid
        stats_data = [
            ("Low Stock Items", "12", Colors.WARNING),
            ("Pending Orders", "5", Colors.INFO),
            ("Warranty Claims", "3", Colors.ERROR),
            ("Total Staff", "8", Colors.SUCCESS),
        ]

        stats_inner = tk.Frame(stats_frame, bg=Colors.BG_LIGHTER)
        stats_inner.pack(fill=tk.X, padx=15, pady=10)

        for label, value, color in stats_data:
            stat_item = tk.Frame(stats_inner, bg=Colors.BG_LIGHTER)
            stat_item.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)

            stat_label = tk.Label(
                stat_item,
                text=label,
                font=("Arial", 10),
                bg=Colors.BG_LIGHTER,
                fg=Colors.TEXT_MEDIUM
            )
            stat_label.pack(anchor=tk.W)

            stat_value = tk.Label(
                stat_item,
                text=value,
                font=("Arial", 14, "bold"),
                bg=Colors.BG_LIGHTER,
                fg=color
            )
            stat_value.pack(anchor=tk.W)

    def _create_recent_activity(self, parent: tk.Frame):
        """Create recent activity section"""

        activity_frame = tk.Frame(parent, bg=Colors.BG_LIGHTER)
        activity_frame.pack(fill=tk.BOTH, expand=True)

        # Title
        activity_title = tk.Label(
            activity_frame,
            text="Recent Transactions",
            font=("Arial", 14, "bold"),
            bg=Colors.BG_LIGHTER,
            fg=Colors.PRIMARY_DARK
        )
        activity_title.pack(anchor=tk.W, padx=15, pady=10)

        # Sample transactions
        transactions = [
            {"time": "14:30", "type": "Sale", "amount": "৳ 5,200", "customer": "Md. Rahul", "status": "Success"},
            {"time": "14:15", "type": "Return", "amount": "৳ 800", "customer": "Aysha Khan", "status": "Completed"},
            {"time": "14:00", "type": "Sale", "amount": "৳ 3,500", "customer": "New Customer", "status": "Success"},
            {"time": "13:45", "type": "Payment", "amount": "৳ 10,000", "customer": "Loyalty Member", "status": "Success"},
        ]

        # Headers
        header_frame = tk.Frame(activity_frame, bg=Colors.BG_LIGHTER)
        header_frame.pack(fill=tk.X, padx=15, pady=5)

        for col, width in [("Time", 0.1), ("Type", 0.15), ("Amount", 0.15), ("Customer", 0.35), ("Status", 0.25)]:
            tk.Label(
                header_frame,
                text=col,
                font=("Arial", 10, "bold"),
                bg=Colors.BG_LIGHTER,
                fg=Colors.TEXT_DARK,
                width=int(width * 60)
            ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Transactions
        for txn in transactions:
            txn_frame = tk.Frame(activity_frame, bg=Colors.BG_LIGHT)
            txn_frame.pack(fill=tk.X, padx=15, pady=2)

            tk.Label(txn_frame, text=txn["time"], bg=Colors.BG_LIGHT, fg=Colors.TEXT_DARK).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
            tk.Label(txn_frame, text=txn["type"], bg=Colors.BG_LIGHT, fg=Colors.PRIMARY).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
            tk.Label(txn_frame, text=txn["amount"], bg=Colors.BG_LIGHT, fg=Colors.SUCCESS, font=("Arial", 10, "bold")).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
            tk.Label(txn_frame, text=txn["customer"], bg=Colors.BG_LIGHT, fg=Colors.TEXT_MEDIUM).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)

            # Status badge
            status_color = Colors.SUCCESS if txn["status"] == "Success" else Colors.INFO
            tk.Label(txn_frame, text=f"✓ {txn['status']}", bg=Colors.BG_LIGHT, fg=status_color, font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=5)

    def _create_footer(self):
        """Create footer with developer credit"""

        try:
            developer_credit = DeveloperCreditLock.get_display_credit(2)
        except:
            developer_credit = "Developed by Mumain Ahmed Sumon | Full Stack Python Developer"

        footer = tk.Frame(self.root, bg=Colors.PRIMARY_DARK, height=40)
        footer.pack(fill=tk.X, side=tk.BOTTOM)

        credit_label = tk.Label(
            footer,
            text=developer_credit,
            font=("Arial", 9),
            bg=Colors.PRIMARY_DARK,
            fg=Colors.TEXT_WHITE
        )
        credit_label.pack(side=tk.RIGHT, padx=15, pady=8)

        lock_indicator = tk.Label(
            footer,
            text=f"{Icons.ICON_LOCK}",
            font=("Arial", 9),
            bg=Colors.PRIMARY_DARK,
            fg=Colors.WARNING
        )
        lock_indicator.pack(side=tk.RIGHT, padx=2)


# For testing
if __name__ == "__main__":
    root = tk.Tk()
    dashboard = DashboardScreen(root, user_role="admin")
    root.mainloop()
