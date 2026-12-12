"""
SmartShop POS - Main Dashboard Screen (Screen 2/11)
মূল ড্যাশবোর্ড - KPI, সতর্কতা, দ্রুত ক্রিয়া
Main dashboard with KPIs, alerts, and quick actions
"""

import tkinter as tk
from tkinter import ttk, messagebox
from typing import Callable, Dict, Any
import datetime
import importlib

try:
    from ui.modern_design import Colors, Typography, Icons, Spacing, ComponentStyles
except ImportError:  # run from inside ui/ directory
    from modern_design import Colors, Typography, Icons, Spacing, ComponentStyles
from security import DeveloperCreditLock


class DashboardScreen:
    """
    Main Dashboard Screen
    মূল ড্যাশবোর্ড স্ক্রিন
    """

    def __init__(self, root: tk.Tk, user_role: str = "admin", db=None,
                 engine=None):
        """Initialize dashboard screen"""
        self.root = root
        self.user_role = user_role
        # Injectable for tests; None means "use the app default DB" /
        # "load the real engine lazily" (production behaviour).
        self._db = db
        self._engine = engine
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
                activeforeground=Colors.TEXT_WHITE,
                command=lambda a=action, lbl=label: self._on_menu(a, lbl)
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
            activebackground=Colors.WARNING,
            command=self._on_logout
        )
        logout_btn.pack(fill=tk.X, side=tk.BOTTOM)

    # Sidebar action -> existing window (module, class). Dashboard itself
    # is this screen, so it refreshes in place instead of opening a window.
    _MENU_WINDOWS = {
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

    def _on_menu(self, action: str, label: str):
        """Open the existing window for a sidebar item, else honest pending."""
        if action == "dashboard":
            self._refresh_dashboard()
            return True
        target = self._MENU_WINDOWS.get(action)
        if target:
            try:
                module = importlib.import_module(target[0])
                window_cls = getattr(module, target[1])
                window_cls(self.root)
                return True
            except Exception:
                pass
        messagebox.showinfo(
            label,
            "সংযোগ বাকি / pending — এই অংশের স্ক্রিন এখনো সংযুক্ত হয়নি।\n"
            "কোনো ভুয়া তথ্য দেখানো হচ্ছে না।")
        return False

    def _refresh_dashboard(self):
        """Rebuild this screen so KPIs/activity reload from the database."""
        for widget in self.root.winfo_children():
            widget.destroy()
        self._build_dashboard_ui()

    def _on_logout(self):
        """Logout via the existing login API if present, then close."""
        if messagebox.askyesno("Logout", "Are you sure you want to logout?"):
            try:
                from auth.login import get_login_manager
                logout = getattr(get_login_manager(), "logout", None)
                if callable(logout):
                    logout()
            except Exception:
                pass
            self.root.destroy()

    @staticmethod
    def _safe_scalar(sql):
        """One real DB value via the existing db API; None if unavailable."""
        try:
            from db import get_db
            fetch_one = getattr(get_db(), "fetch_one", None)
            if not callable(fetch_one):
                return None
            row = fetch_one(sql)
            if not row:
                return None
            values = list(dict(row).values()) if isinstance(row, dict) \
                else list(row)
            return values[0] if values else None
        except Exception:
            return None

    @staticmethod
    def _safe_rows(sql):
        """Real DB rows; None if unavailable ([] means genuinely empty)."""
        try:
            from db import get_db
            fetch_all = getattr(get_db(), "fetch_all", None)
            if not callable(fetch_all):
                return None
            rows = fetch_all(sql)
            return list(rows) if rows is not None else None
        except Exception:
            return None

    @staticmethod
    def _fmt(value, prefix=""):
        return "—" if value is None else f"{prefix}{value}"

    @staticmethod
    def _dashboard_kpis():
        """Real Step 5 KPIs (today sales/profit/expenses, due, low stock)
        from expense_module.day_end; None when the DB is unavailable."""
        try:
            from expense_module.day_end import get_dashboard_kpis
            return get_dashboard_kpis()
        except Exception:
            return None

    def _sync_indicator_text(self):
        """One-line sync summary for the footer; never raises and never
        blocks the dashboard when sync is unavailable."""
        try:
            from ui.ui_cloud_sync import get_sync_indicator_text
            return get_sync_indicator_text(db=self._db,
                                           engine=self._engine)
        except Exception:
            return "☁️ সিঙ্ক: —"

    @staticmethod
    def _fmt_money(value):
        """BDT amount with 2dp, or '—' when unavailable."""
        if value is None:
            return "—"
        try:
            from core.money import quantize_bdt
            return f"৳ {quantize_bdt(value):,.2f}"
        except Exception:
            return f"৳ {value}"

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

        # Real DB values only; "—" + pending note when unavailable,
        # never a hardcoded 0 presented as data.
        today_sales = self._safe_scalar(
            "SELECT COALESCE(SUM(total_amount), 0) FROM sales "
            "WHERE date(created_at, 'localtime') = date('now', 'localtime')")
        total_revenue = self._safe_scalar(
            "SELECT COALESCE(SUM(total_amount), 0) FROM sales")
        customers = self._safe_scalar(
            "SELECT COUNT(*) FROM customers WHERE is_active = 1")
        products = self._safe_scalar(
            "SELECT COUNT(*) FROM products WHERE is_active = 1")
        kpis = [
            {"title": "Today Sales", "value": self._fmt(today_sales, "৳ "),
             "icon": "💰", "color": Colors.SUCCESS},
            {"title": "Total Revenue", "value": self._fmt(total_revenue, "৳ "),
             "icon": "💵", "color": Colors.PRIMARY},
            {"title": "Customers", "value": self._fmt(customers),
             "icon": "👥", "color": Colors.SECONDARY},
            {"title": "Products", "value": self._fmt(products),
             "icon": "📦", "color": Colors.INFO},
        ]

        for kpi in kpis:
            self._create_kpi_card(kpi_frame, kpi)

        if None in (today_sales, total_revenue, customers, products):
            tk.Label(
                parent,
                text="কিছু তথ্য সংযোগ বাকি / pending — ভুয়া সংখ্যা দেখানো হচ্ছে না।",
                font=("Arial", 10), bg=Colors.BG_LIGHT, fg=Colors.TEXT_MEDIUM
            ).pack(anchor=tk.W, pady=(0, 10))

        # Step 5 row: profit / expenses / due from the real DB (no fake
        # numbers). Empty shop => genuine ৳ 0.00; unavailable DB => "—".
        kpi2_frame = tk.Frame(parent, bg=Colors.BG_LIGHT)
        kpi2_frame.pack(fill=tk.X, pady=(0, 20))
        kpis2 = self._dashboard_kpis()
        if kpis2 is None:
            tk.Label(
                kpi2_frame,
                text="লাভ/খরচ/বাকির তথ্য সংযোগ বাকি / pending — ভুয়া সংখ্যা দেখানো হচ্ছে না।",
                font=("Arial", 10), bg=Colors.BG_LIGHT, fg=Colors.TEXT_MEDIUM
            ).pack(anchor=tk.W)
        else:
            profit = kpis2["today_profit"]
            profit_color = Colors.ERROR if profit is not None and profit < 0 \
                else Colors.SUCCESS
            kpis2_cards = [
                {"title": "Today Profit (আজকের লাভ)",
                 "value": self._fmt_money(profit),
                 "icon": "📈", "color": profit_color},
                {"title": "Today Expenses (আজকের খরচ)",
                 "value": self._fmt_money(kpis2["today_expenses"]),
                 "icon": "💸", "color": Colors.WARNING},
                {"title": "Total Due (মোট বাকি)",
                 "value": self._fmt_money(kpis2["due_total"]),
                 "icon": "🧾", "color": Colors.ERROR},
            ]
            for kpi in kpis2_cards:
                self._create_kpi_card(kpi2_frame, kpi)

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

        # Stats grid — real DB values, "—" when unavailable
        low_stock = self._safe_scalar(
            "SELECT COUNT(*) FROM products WHERE is_active = 1 "
            "AND stock_quantity <= low_stock_alert")
        pending_orders = self._safe_scalar(
            "SELECT COUNT(*) FROM online_orders "
            "WHERE delivery_status = 'pending'")
        warranty_claims = self._safe_scalar(
            "SELECT COUNT(*) FROM warranty_claims "
            "WHERE claim_status = 'pending'")
        total_staff = self._safe_scalar(
            "SELECT COUNT(*) FROM users WHERE is_active = 1")
        stats_data = [
            ("Low Stock Items", self._fmt(low_stock), Colors.WARNING),
            ("Pending Orders", self._fmt(pending_orders), Colors.INFO),
            ("Warranty Claims", self._fmt(warranty_claims), Colors.ERROR),
            ("Total Staff", self._fmt(total_staff), Colors.SUCCESS),
        ]
        if None in (low_stock, pending_orders, warranty_claims, total_staff):
            tk.Label(
                stats_frame,
                text="কিছু তথ্য সংযোগ বাকি / pending — ভুয়া সংখ্যা দেখানো হচ্ছে না।",
                font=("Arial", 10), bg=Colors.BG_LIGHTER,
                fg=Colors.TEXT_MEDIUM
            ).pack(anchor=tk.W, padx=15)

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

        # Real recent sales; None = unavailable (pending), [] = truly empty
        rows = self._safe_rows(
            "SELECT s.created_at AS time, s.invoice_no AS type, "
            "s.total_amount AS amount, c.name AS customer, "
            "s.status AS status FROM sales s "
            "LEFT JOIN customers c ON c.id = s.customer_id "
            "ORDER BY s.created_at DESC, s.id DESC LIMIT 10")
        transactions = [
            {
                "time": str(row.get("time") or "—"),
                "type": str(row.get("type") or "Sale"),
                "amount": self._fmt(row.get("amount"), "৳ "),
                "customer": str(row.get("customer") or "—"),
                "status": str(row.get("status") or "—"),
            }
            for row in (rows or []) if isinstance(row, dict)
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
            done = txn["status"].lower() in ("success", "completed")
            status_color = Colors.SUCCESS if done else Colors.INFO
            tk.Label(txn_frame, text=f"✓ {txn['status']}" if done else txn["status"], bg=Colors.BG_LIGHT, fg=status_color, font=("Arial", 9, "bold")).pack(side=tk.LEFT, padx=5)

        if rows is None:
            tk.Label(activity_frame,
                     text="সংযোগ বাকি / pending — লেনদেনের তথ্য পাওয়া যায়নি।",
                     font=("Arial", 11), bg=Colors.BG_LIGHTER,
                     fg=Colors.TEXT_MEDIUM).pack(padx=15, pady=10)
        elif not transactions:
            tk.Label(activity_frame, text="No recent transactions",
                     font=("Arial", 11), bg=Colors.BG_LIGHTER,
                     fg=Colors.TEXT_MEDIUM).pack(padx=15, pady=10)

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

        # Step 8: small live sync status (pending count / last sync);
        # defensive — a missing sync engine never breaks the dashboard.
        self.sync_status_label = tk.Label(
            footer,
            text=self._sync_indicator_text(),
            font=("Arial", 9),
            bg=Colors.PRIMARY_DARK,
            fg=Colors.TEXT_WHITE
        )
        self.sync_status_label.pack(side=tk.LEFT, padx=15, pady=8)


# For testing
if __name__ == "__main__":
    root = tk.Tk()
    dashboard = DashboardScreen(root, user_role="admin")
    root.mainloop()
