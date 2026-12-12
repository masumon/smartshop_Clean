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

        user_name = (self.user.get('full_name') or self.user.get('username') or '—')[:15]
        user_role = str(self.user.get('role') or self.user.get('role_name') or '')[:20]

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
            ("Sales", lambda: self.open_section("Sales")),
            ("Products", lambda: self.open_section("Products")),
            ("Customers", lambda: self.open_section("Customers")),
            ("Reports", lambda: self.open_section("Reports")),
            ("Services", lambda: self.open_section("Services")),
            ("Quotations", lambda: self.open_section("Quotations")),
            ("Payments", lambda: self.open_section("Payments")),
            ("AI Assistant", lambda: self.open_section("AI")),
            ("SMS", lambda: self.open_section("SMS")),
            ("Users", lambda: self.open_section("Users")),
            ("Orders", lambda: self.open_section("Orders")),
            ("Cloud Sync", lambda: self.open_section("Cloud")),
            ("Backup", lambda: self.open_section("Backup")),
            ("Settings", lambda: self.open_section("Settings")),
            ("Warranty", lambda: self.open_section("Warranty")),
            ("Expenses", lambda: self.open_section("Expenses")),
            ("Loyalty", lambda: self.open_section("Loyalty")),
        ]

        from ui.ui_theme import menu_label
        for menu_text, command in menu_items:
            btn = tk.Button(
                menu_frame,
                text=menu_label(menu_text),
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
            text="🏠 ড্যাশবোর্ড (Dashboard Overview)",
            font=("Arial", 16, "bold"),
            fg=self.COLORS['text_dark'],
            bg=self.COLORS['main_bg']
        )
        title.pack(fill=tk.X, padx=15, pady=(15, 10))

        # Key metrics
        metrics_frame = tk.Frame(self.content_frame, bg=self.COLORS['main_bg'])
        metrics_frame.pack(fill=tk.X, padx=15, pady=10)

        # Real values only; "—" + pending note when data is unavailable
        total_sales = self.safe_scalar("SELECT COALESCE(SUM(total_amount),0) FROM sales")
        products = self.safe_scalar("SELECT COUNT(*) FROM products")
        customers = self.safe_scalar("SELECT COUNT(*) FROM customers")
        orders = self.safe_scalar("SELECT COUNT(*) FROM online_orders")
        self.create_metric_card(metrics_frame, "মোট বিক্রয় (Total Sales)",
                                self.fmt_metric(total_sales, "৳ "), self.COLORS['primary'])
        self.create_metric_card(metrics_frame, "পণ্য (Products)",
                                self.fmt_metric(products), self.COLORS['success'])
        self.create_metric_card(metrics_frame, "কাস্টমার (Customers)",
                                self.fmt_metric(customers), self.COLORS['warning'])
        self.create_metric_card(metrics_frame, "অনলাইন অর্ডার (Orders)",
                                self.fmt_metric(orders), self.COLORS['info'])
        if None in (total_sales, products, customers, orders):
            tk.Label(self.content_frame,
                     text="কিছু তথ্য সংযোগ বাকি / pending — ভুয়া সংখ্যা দেখানো হচ্ছে না।",
                     font=("Arial", 10), fg=self.COLORS['text_light'],
                     bg=self.COLORS['main_bg']).pack(fill=tk.X, padx=15)

        # Recent transactions — real sales; the empty state is shown only
        # when the query succeeds and there really are no sales, while an
        # unavailable database shows an honest pending note instead.
        recent_rows = self._safe_rows(
            "SELECT s.invoice_no AS invoice_no, s.total_amount AS amount, "
            "s.status AS status, s.created_at AS created_at, "
            "c.name AS customer FROM sales s "
            "LEFT JOIN customers c ON c.id = s.customer_id "
            "ORDER BY s.created_at DESC, s.id DESC LIMIT 10")

        def populate_transactions(frame):
            if recent_rows is None:
                tk.Label(
                    frame,
                    text="সংযোগ বাকি / pending — লেনদেনের তথ্য পাওয়া যায়নি।",
                    font=("Arial", 11),
                    fg=self.COLORS['text_light'],
                    bg=self.COLORS['card_bg']
                ).pack(pady=20)
                return
            if not recent_rows:
                tk.Label(
                    frame,
                    text="সাম্প্রতিক লেনদেন নেই (No recent transactions)",
                    font=("Arial", 11),
                    fg=self.COLORS['text_light'],
                    bg=self.COLORS['card_bg']
                ).pack(pady=20)
                return
            for row in recent_rows:
                if not isinstance(row, dict):
                    continue
                amount = row.get('amount')
                text = (
                    f"{row.get('created_at') or '—'}  •  "
                    f"{row.get('invoice_no') or 'Sale'}  •  "
                    f"{row.get('customer') or '—'}  •  "
                    f"{'—' if amount is None else f'৳ {amount}'}  •  "
                    f"{row.get('status') or '—'}"
                )
                tk.Label(
                    frame, text=text, font=("Arial", 11),
                    fg=self.COLORS['text_dark'], bg=self.COLORS['card_bg'],
                    anchor="w",
                ).pack(fill=tk.X, pady=2)

        self.create_card(
            self.content_frame,
            "সাম্প্রতিক লেনদেন (Recent Transactions)",
            populate_transactions
        )

        # Daily summary — today's real sales/expense totals; pending only
        # when the underlying query is unavailable (a real ৳ 0 stays ৳ 0).
        today_sales = self.safe_scalar(
            "SELECT COALESCE(SUM(total_amount), 0) FROM sales "
            "WHERE date(created_at, 'localtime') = date('now', 'localtime')")
        today_count = self.safe_scalar(
            "SELECT COUNT(*) FROM sales "
            "WHERE date(created_at, 'localtime') = date('now', 'localtime')")
        today_expenses = self.safe_scalar(
            "SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE "
            "(expense_date IS NOT NULL "
            "AND date(expense_date) = date('now', 'localtime')) OR "
            "(expense_date IS NULL "
            "AND date(created_at, 'localtime') = date('now', 'localtime'))")

        def populate_summary(frame):
            if today_sales is None and today_count is None \
                    and today_expenses is None:
                tk.Label(
                    frame,
                    text="সংযোগ বাকি / pending — আজকের সারসংক্ষেপ পাওয়া যায়নি।",
                    font=("Arial", 11),
                    fg=self.COLORS['text_light'],
                    bg=self.COLORS['card_bg']
                ).pack(pady=20)
                return
            lines = [
                f"আজকের বিক্রয়: {self.fmt_metric(today_sales, '৳ ')}",
                f"আজকের লেনদেন: {self.fmt_metric(today_count)} টি",
                f"আজকের খরচ: {self.fmt_metric(today_expenses, '৳ ')}",
            ]
            for line in lines:
                tk.Label(
                    frame, text=line, font=("Arial", 11),
                    fg=self.COLORS['text_dark'], bg=self.COLORS['card_bg'],
                    anchor="w",
                ).pack(fill=tk.X, pady=2)
            if None in (today_sales, today_count, today_expenses):
                tk.Label(
                    frame,
                    text="কিছু তথ্য সংযোগ বাকি / pending।",
                    font=("Arial", 10),
                    fg=self.COLORS['text_light'],
                    bg=self.COLORS['card_bg'],
                    anchor="w",
                ).pack(fill=tk.X, pady=2)

        self.create_card(
            self.content_frame,
            "আজকের সারসংক্ষেপ (Daily Summary)",
            populate_summary
        )

    @staticmethod
    def _safe_rows(sql):
        """Real DB rows via existing db API; None if unavailable."""
        try:
            from db import get_db
            fetch_all = getattr(get_db(), "fetch_all", None)
            if not callable(fetch_all):
                return None
            rows = fetch_all(sql)
            return list(rows) if rows is not None else None
        except Exception:
            return None

    def show_section(self, section_name):
        """Compatibility: open existing screen or honest pending."""
        return self.open_section(section_name)

    def _show_section_pending(self, section_name):
        """Display specific section (pending page)"""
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
            text="সংযোগ বাকি / pending — এই অংশের স্ক্রিন এখনো সংযুক্ত হয়নি।",
            font=("Arial", 12),
            fg=self.COLORS['text_light'],
            bg=self.COLORS['main_bg']
        )
        content.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)

    def logout(self):
        """Handle logout"""
        if messagebox.askyesno("লগআউট (Logout)",
                               "আপনি কি লগআউট করতে চান? "
                               "(Are you sure you want to logout?)"):
            self.root.destroy()
