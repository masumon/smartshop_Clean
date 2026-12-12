"""
SmartShop POS - Analytics Dashboard (Refactored)
Base class এর উপর ভিত্তি করে তৈরি - Light blue theme সহ
"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta
import sys
sys.path.insert(0, '.')

try:  # charting is optional; dashboard must still open without it
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.figure import Figure
except Exception:
    FigureCanvasTkAgg = None
    Figure = None

from ui.ui_base_dashboard import BaseDashboard


class ProfessionalAnalyticsDashboard(BaseDashboard):
    """
    Analytics Dashboard Implementation
    Base dashboard থেকে extend করে analytics-specific features যোগ করে
    Light blue theme সহ
    """

    def __init__(self, root, user_data=None):
        """Initialize analytics dashboard"""
        user_data = user_data or {}  # no fake admin identity

        super().__init__(
            root,
            user_data,
            title="SmartShop POS - Analytics Dashboard"
        )

    def get_colors(self):
        """Light-blue identity; dark palette when dark mode is on."""
        if getattr(self, 'theme_name', 'professional') == 'dark':
            from ui.ui_theme import palette_for
            return palette_for('dark')
        return {
            'sidebar': '#c9dff0',
            'sidebar_hover': '#b3d9f2',
            # Dark text on the light-blue sidebar (readable, WCAG AA);
            # without this key the menu fell back inconsistently.
            'sidebar_text': '#1a1a1a',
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

        user_name = (self.user.get('full_name') or self.user.get('username') or '—')[:15]
        user_role = str(self.user.get('role') or self.user.get('role_name') or '')[:20]

        tk.Label(
            user_info,
            text=f"Analytics: {user_name}",
            font=("Arial", 10, "bold"),
            bg=self.COLORS['sidebar_hover'],
            fg=self.COLORS.get('sidebar_text', '#1a1a1a')
        ).pack(anchor="w")

        tk.Label(
            user_info,
            text=user_role,
            font=("Arial", 8),
            bg=self.COLORS['sidebar_hover'],
            fg=self.COLORS.get('text_light', '#666666')
        ).pack(anchor="w")

        # Menu — scrollable, because it now carries EVERY section.
        menu_container = tk.Frame(sidebar, bg=self.COLORS['sidebar'])
        menu_container.pack(fill=tk.BOTH, expand=True, padx=5, pady=10)

        menu_canvas = tk.Canvas(menu_container, bg=self.COLORS['sidebar'],
                                highlightthickness=0)
        menu_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        menu_scrollbar = ttk.Scrollbar(menu_container, orient=tk.VERTICAL,
                                       command=menu_canvas.yview)
        menu_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        menu_canvas.configure(yscrollcommand=menu_scrollbar.set)

        menu_frame = tk.Frame(menu_canvas, bg=self.COLORS['sidebar'])
        menu_window = menu_canvas.create_window(
            (0, 0), window=menu_frame, anchor="nw")
        # Keep refs so tests/other code can find the scrollable menu.
        self.menu_canvas = menu_canvas
        self.menu_frame = menu_frame
        self.menu_scrollbar = menu_scrollbar

        def _on_frame_configure(event=None):
            menu_canvas.configure(scrollregion=menu_canvas.bbox("all"))

        def _on_canvas_configure(event=None):
            # Width sync: buttons stretch to the canvas width instead
            # of staying at their natural (possibly clipped) width.
            if event is not None and event.width > 1:
                menu_canvas.itemconfigure(menu_window, width=event.width)

        menu_frame.bind("<Configure>", _on_frame_configure)
        menu_canvas.bind("<Configure>", _on_canvas_configure)

        def _on_menu_mousewheel(event):
            # Windows delta + Linux Button-4/5. Bound per-widget (not
            # bind_all) and returns "break" so the content area's
            # bind_all wheel handler does not also scroll.
            delta = getattr(event, 'delta', 0) or 0
            if delta:
                menu_canvas.yview_scroll(
                    int(-1 * (delta / 120)) or (-1 if delta > 0 else 1),
                    "units")
            elif getattr(event, 'num', None) == 4:
                menu_canvas.yview_scroll(-1, "units")
            elif getattr(event, 'num', None) == 5:
                menu_canvas.yview_scroll(1, "units")
            return "break"

        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            menu_canvas.bind(sequence, _on_menu_mousewheel)
            menu_frame.bind(sequence, _on_menu_mousewheel)

        # ALL sections, same as the Professional dashboard, PLUS the
        # analytics-specific entries that were here before — nothing
        # dropped, so this dashboard never looks feature-less.
        menu_items = [
            ("🏠 মূল ড্যাশবোর্ড (Professional)",
             self.open_professional_dashboard),
            ("Dashboard", self.load_dashboard_data),
            ("Analytics", self.load_dashboard_data),
            ("Sales", lambda: self.open_section("Sales")),
            ("Sales Analytics", lambda: self.open_section("Sales")),
            ("Products", lambda: self.open_section("Products")),
            ("Product Analytics", lambda: self.open_section("Products")),
            ("Customers", lambda: self.open_section("Customers")),
            ("Customer Analytics", lambda: self.open_section("Customers")),
            ("Reports", lambda: self.open_section("Reports")),
            ("Revenue Trends", lambda: self.open_section("Revenue")),
            ("Performance", lambda: self.show_analytics("Performance")),
            ("Inventory", lambda: self.open_section("Inventory")),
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
                fg=self.COLORS.get('sidebar_text', '#1a1a1a'),
                anchor="w",
                padx=15,
                pady=7,
                relief=tk.FLAT,
                bd=0,
                activebackground=self.COLORS['sidebar_hover'],
                activeforeground=self.COLORS.get('sidebar_text', '#1a1a1a'),
                cursor="hand2"
            )
            btn.pack(fill=tk.X, padx=0, pady=1)
            btn.bind(
                "<Enter>",
                lambda e, b=btn: b.config(bg=self.COLORS['sidebar_hover'])
            )
            btn.bind(
                "<Leave>",
                lambda e, b=btn: b.config(bg=self.COLORS['sidebar'])
            )
            # Wheel over a button scrolls the menu, not the content.
            for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                btn.bind(sequence, _on_menu_mousewheel)

        menu_frame.update_idletasks()
        menu_canvas.configure(scrollregion=menu_canvas.bbox("all"))

    def open_professional_dashboard(self):
        """Back to the full-feature Professional dashboard, same window."""
        from ui.ui_professional_dashboard_v2 import ProfessionalDashboard
        for widget in self.root.winfo_children():
            widget.destroy()
        return ProfessionalDashboard(self.root, self.user)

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

        revenue = self.safe_scalar("SELECT COALESCE(SUM(total_amount),0) FROM sales")
        avg_order = self.safe_scalar("SELECT AVG(total_amount) FROM sales")
        transactions = self.safe_scalar("SELECT COUNT(*) FROM sales")
        self.create_metric_card(metrics_frame, "Total Revenue",
                                self.fmt_metric(revenue, "৳ "), self.COLORS['primary'])
        self.create_metric_card(metrics_frame, "Avg Order",
                                self.fmt_metric(
                                    round(avg_order, 2) if isinstance(avg_order, float) else avg_order,
                                    "৳ "), self.COLORS['success'])
        self.create_metric_card(metrics_frame, "Transactions",
                                self.fmt_metric(transactions), self.COLORS['warning'])
        # Growth has no honest source yet — pending, not a fake 0%
        self.create_metric_card(metrics_frame, "Growth", "—", self.COLORS['info'])

        # Charts section
        def populate_charts(frame):
            # Real last-7-days sales only; otherwise honest pending (no zero chart)
            rows = None
            try:
                from db import get_db
                fetch_all = getattr(get_db(), "fetch_all", None)
                if callable(fetch_all):
                    rows = fetch_all(
                        "SELECT date(created_at) AS d, COALESCE(SUM(total_amount),0) AS t "
                        "FROM sales WHERE created_at >= date('now','-6 days') "
                        "GROUP BY date(created_at) ORDER BY d")
            except Exception:
                rows = None
            if not rows or Figure is None or FigureCanvasTkAgg is None:
                tk.Label(
                    frame,
                    text="সংযোগ বাকি / pending — চার্টের জন্য আসল বিক্রির তথ্য পাওয়া যায়নি।",
                    font=("Arial", 11), fg=self.COLORS['text_light'],
                    bg=self.COLORS['card_bg']
                ).pack(pady=20)
                return
            try:
                fig = Figure(figsize=(8, 3), dpi=100)
                ax = fig.add_subplot(111)
                days = [str(dict(r).get('d', '')) for r in rows]
                sales = [float(dict(r).get('t') or 0) for r in rows]
                ax.plot(days, sales, marker='o', linestyle='-', linewidth=2, color='#3b82f6')
                ax.fill_between(range(len(days)), sales, alpha=0.3, color='#3b82f6')
                ax.set_title('Weekly Sales Trend', fontsize=12, fontweight='bold')
                ax.set_ylabel('Sales (৳)')
                ax.grid(True, alpha=0.3)
                canvas = FigureCanvasTkAgg(fig, master=frame)
                canvas.draw()
                canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
            except Exception:
                tk.Label(frame, text="সংযোগ বাকি / pending — চার্ট দেখানো যায়নি।",
                         fg=self.COLORS['text_light'],
                         bg=self.COLORS['card_bg']).pack(pady=20)

        self.create_card(
            self.content_frame,
            "Weekly Sales Trend",
            populate_charts
        )

        # Summary stats
        def populate_summary(frame):
            total_customers = self.safe_scalar("SELECT COUNT(*) FROM customers")
            new_today = self.safe_scalar(
                "SELECT COUNT(*) FROM customers WHERE date(created_at) = date('now')")
            stats_data = [
                ("Total Customers", self.fmt_metric(total_customers)),
                ("New Customers (Today)", self.fmt_metric(new_today)),
                ("Repeat Customers", "—"),  # সংযোগ বাকি / pending
                ("Average Customer Value", "—"),  # সংযোগ বাকি / pending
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
            text="সংযোগ বাকি / pending — এই অ্যানালিটিক্স স্ক্রিন এখনো সংযুক্ত হয়নি।",
            font=("Arial", 12),
            fg=self.COLORS['text_light'],
            bg=self.COLORS['main_bg']
        )
        content.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)

    def get_topbar_title(self):
        """Custom topbar title"""
        return "Analytics Dashboard - Real-time Insights"
