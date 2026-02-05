"""
SmartShop POS - Base Dashboard Class
সব ড্যাশবোর্ডের জন্য unified base class
Common functionality এবং styling এ centralized
"""
import tkinter as tk
from tkinter import ttk, messagebox
from abc import ABC, abstractmethod
import sys
sys.path.insert(0, '.')


class BaseDashboard(ABC):
    """
    Base class for all dashboard implementations
    Common UI patterns, color schemes, এবং utility methods
    """

    # Default color scheme
    DEFAULT_COLORS = {
        'sidebar': '#1a1f36',
        'sidebar_hover': '#262d45',
        'main_bg': '#f5f7fa',
        'card_bg': '#ffffff',
        'primary': '#3b82f6',
        'success': '#10b981',
        'warning': '#f59e0b',
        'danger': '#ef4444',
        'info': '#8b5cf6',
        'text_dark': '#1e293b',
        'text_light': '#64748b',
        'border': '#e2e8f0'
    }

    def __init__(self, root, user_data, title="SmartShop POS Dashboard"):
        """
        Initialize base dashboard

        Args:
            root: Tkinter root window
            user_data: Current user information
            title: Window title
        """
        self.root = root
        self.user = user_data
        self.title = title
        self.COLORS = self.get_colors()

        # Setup window
        self.root.title(self.title)
        self.root.state('zoomed')
        self.root.geometry("1600x900")

        # Initialize dashboard
        self.setup_ui()
        self.load_dashboard_data()

    def get_colors(self):
        """
        Get color scheme (can be overridden by subclasses)
        Subclasses can provide custom colors
        """
        return self.DEFAULT_COLORS.copy()

    def setup_ui(self):
        """
        Setup main UI structure
        Template method - calls abstract methods for specific implementations
        """
        # Main container
        main = tk.Frame(self.root, bg=self.COLORS['main_bg'])
        main.pack(fill=tk.BOTH, expand=True)

        # Create sidebar
        self.create_sidebar(main)

        # Create right panel
        right = tk.Frame(main, bg=self.COLORS['main_bg'])
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # Create top bar
        self.create_topbar(right)

        # Create scrollable content area
        self.create_content_area(right)

    def create_sidebar(self, parent):
        """
        Create sidebar with navigation menu
        Subclasses can override for different menu items
        """
        sidebar = tk.Frame(parent, bg=self.COLORS['sidebar'], width=260)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False)

        # Logo area
        self.create_logo_area(sidebar)

        # Navigation menu
        self.create_menu(sidebar)

        # Bottom area (logout, etc)
        self.create_sidebar_footer(sidebar)

    def create_logo_area(self, sidebar):
        """Logo and app name in sidebar"""
        logo_frame = tk.Frame(sidebar, bg=self.COLORS['sidebar'])
        logo_frame.pack(fill=tk.X, padx=20, pady=20)

        tk.Label(
            logo_frame,
            text="SmartShop POS",
            font=("Arial", 16, "bold"),
            fg="#ffffff",
            bg=self.COLORS['sidebar']
        ).pack()

        tk.Label(
            logo_frame,
            text="v3.0.0",
            font=("Arial", 9),
            fg="#8b8b8b",
            bg=self.COLORS['sidebar']
        ).pack()

    @abstractmethod
    def create_menu(self, sidebar):
        """
        Create navigation menu
        Must be implemented by subclasses
        """
        pass

    def create_sidebar_footer(self, sidebar):
        """Sidebar footer with user info and logout"""
        footer = tk.Frame(sidebar, bg=self.COLORS['sidebar_hover'])
        footer.pack(side=tk.BOTTOM, fill=tk.X)

        # User info
        user_name = self.user.get('full_name', 'User')
        tk.Label(
            footer,
            text=f"Logged in as:\n{user_name}",
            font=("Arial", 9),
            fg="#ffffff",
            bg=self.COLORS['sidebar_hover'],
            justify=tk.LEFT
        ).pack(padx=15, pady=10, fill=tk.X)

    def create_topbar(self, parent):
        """Create top bar with title and user controls"""
        topbar = tk.Frame(parent, bg=self.COLORS['card_bg'], height=60)
        topbar.pack(fill=tk.X, padx=10, pady=10)
        topbar.pack_propagate(False)

        # Title
        tk.Label(
            topbar,
            text=self.get_topbar_title(),
            font=("Arial", 18, "bold"),
            fg=self.COLORS['text_dark'],
            bg=self.COLORS['card_bg']
        ).pack(side=tk.LEFT, padx=20, pady=15)

    def get_topbar_title(self):
        """Get title for topbar (can be overridden)"""
        return self.title

    def create_content_area(self, parent):
        """Create scrollable content area"""
        canvas = tk.Canvas(parent, bg=self.COLORS['main_bg'], highlightthickness=0)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scrollbar = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=canvas.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        canvas.configure(yscrollcommand=scrollbar.set)

        # Scrollable frame
        self.content_frame = tk.Frame(canvas, bg=self.COLORS['main_bg'])
        canvas.create_window((0, 0), window=self.content_frame, anchor="nw")

        def on_frame_configure(event=None):
            canvas.configure(scrollregion=canvas.bbox("all"))

        self.content_frame.bind("<Configure>", on_frame_configure)

        # Mouse wheel scrolling
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        canvas.bind_all("<MouseWheel>", _on_mousewheel)

    @abstractmethod
    def load_dashboard_data(self):
        """
        Load and display dashboard data
        Must be implemented by subclasses
        """
        pass

    # Common utility methods

    def create_card(self, parent, title, content_func=None):
        """
        Create a dashboard card with title

        Args:
            parent: Parent frame
            title: Card title
            content_func: Optional function to populate card content

        Returns:
            card frame
        """
        card = tk.Frame(parent, bg=self.COLORS['card_bg'], relief=tk.FLAT, bd=1)
        card.pack(fill=tk.BOTH, expand=False, padx=10, pady=10)

        # Title
        title_frame = tk.Frame(card, bg=self.COLORS['primary'])
        title_frame.pack(fill=tk.X)

        tk.Label(
            title_frame,
            text=title,
            font=("Arial", 12, "bold"),
            fg="#ffffff",
            bg=self.COLORS['primary']
        ).pack(padx=15, pady=10, anchor='w')

        # Content
        content = tk.Frame(card, bg=self.COLORS['card_bg'])
        content.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)

        if content_func:
            content_func(content)

        return card

    def show_info(self, title, message):
        """Show info message box"""
        messagebox.showinfo(title, message)

    def show_error(self, title, message):
        """Show error message box"""
        messagebox.showerror(title, message)

    def show_success(self, title, message):
        """Show success message box"""
        messagebox.showinfo(title, message)

    def create_metric_card(self, parent, label, value, color=None):
        """
        Create a metric display card

        Args:
            parent: Parent frame
            label: Metric label
            value: Metric value
            color: Optional color override
        """
        color = color or self.COLORS['primary']

        frame = tk.Frame(parent, bg=self.COLORS['card_bg'], relief=tk.RAISED, bd=1)
        frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Color bar
        bar = tk.Frame(frame, bg=color, height=4)
        bar.pack(fill=tk.X)

        # Label
        tk.Label(
            frame,
            text=label,
            font=("Arial", 10),
            fg=self.COLORS['text_light'],
            bg=self.COLORS['card_bg']
        ).pack(padx=10, pady=(10, 5), anchor='w')

        # Value
        tk.Label(
            frame,
            text=str(value),
            font=("Arial", 18, "bold"),
            fg=self.COLORS['text_dark'],
            bg=self.COLORS['card_bg']
        ).pack(padx=10, pady=(5, 10), anchor='w')

    def run(self):
        """Start the dashboard"""
        self.root.mainloop()
