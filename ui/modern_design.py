"""
SmartShop POS - Modern Enterprise UI Design System
আধুনিক এন্টারপ্রাইজ ডিজাইন সিস্টেম - রঙ, ফন্ট, আইকন
Color palette, typography, icons for all UI components
"""

from enum import Enum
from typing import Dict, Tuple

# ========================================
# COLOR PALETTE
# ========================================

class Colors:
    """
    Enterprise color palette
    এন্টারপ্রাইজ রঙের সমষ্টি
    """

    # Primary Colors
    PRIMARY_DARK = "#0B1220"      # Deep Navy - Headers, sidebars
    PRIMARY_DARK_ACCENT = "#006A4E"  # Dark Green - Accents
    PRIMARY = "#3B82F6"             # Bright Blue - Buttons, links
    PRIMARY_LIGHT = "#60A5FA"       # Light Blue - Hover states

    # Secondary Colors
    SECONDARY = "#FFC107"          # Amber - Warnings, attention
    SECONDARY_LIGHT = "#FFD54F"    # Light Amber - Hover states

    # Status Colors
    SUCCESS = "#4CAF50"            # Green - Success messages
    WARNING = "#FFC107"            # Amber - Warnings
    ERROR = "#DC2626"              # Red - Errors
    INFO = "#3B82F6"               # Blue - Information
    DISABLED = "#9CA3AF"           # Gray - Disabled elements

    # Background Colors
    BG_LIGHT = "#F3F4F6"           # Light Gray - Backgrounds
    BG_LIGHTER = "#FFFFFF"         # White - Cards, modals
    BG_DARK = "#1F2937"            # Dark Gray - Dark mode
    BG_DARKER = "#111827"          # Darker - Dark mode

    # Text Colors
    TEXT_DARK = "#1F2937"          # Dark text
    TEXT_MEDIUM = "#4B5563"        # Medium text
    TEXT_LIGHT = "#9CA3AF"         # Light text
    TEXT_WHITE = "#FFFFFF"         # White text
    TEXT_INVERSE = "#F3F4F6"       # Inverse text

    # Gradients
    GRADIENT_BLUE_TO_PURPLE = ("from-#3B82F6", "to-#8B5CF6")
    GRADIENT_GREEN_TO_BLUE = ("from-#10B981", "to-#3B82F6")
    GRADIENT_ORANGE_TO_RED = ("from-#F97316", "to-#EF4444")

    @staticmethod
    def get_status_color(status: str) -> str:
        """Get color for status"""
        status_map = {
            "success": Colors.SUCCESS,
            "error": Colors.ERROR,
            "warning": Colors.WARNING,
            "info": Colors.INFO,
            "pending": Colors.SECONDARY,
            "active": Colors.PRIMARY,
            "inactive": Colors.DISABLED
        }
        return status_map.get(status, Colors.TEXT_LIGHT)


# ========================================
# TYPOGRAPHY
# ========================================

class Typography:
    """
    Typography system
    টাইপোগ্রাফি সিস্টেম
    """

    # Font families
    FONT_FAMILY_PRIMARY = "Segoe UI, Tahoma, Geneva, Verdana, sans-serif"
    FONT_FAMILY_MONO = "'Courier New', Courier, monospace"
    FONT_FAMILY_BANGLA = "Noto Sans Bengali, SolaimanLipi, Arial, sans-serif"

    # Font sizes
    FONT_SIZE_XXL = 32  # Page titles
    FONT_SIZE_XL = 24   # Section titles
    FONT_SIZE_LG = 20   # Subtitles
    FONT_SIZE_BASE = 14 # Body text
    FONT_SIZE_SM = 12   # Labels
    FONT_SIZE_XS = 10   # Help text

    # Font weights
    FONT_WEIGHT_LIGHT = 300
    FONT_WEIGHT_NORMAL = 400
    FONT_WEIGHT_MEDIUM = 500
    FONT_WEIGHT_SEMIBOLD = 600
    FONT_WEIGHT_BOLD = 700

    # Line heights
    LINE_HEIGHT_TIGHT = 1.2
    LINE_HEIGHT_NORMAL = 1.5
    LINE_HEIGHT_RELAXED = 1.75

    @staticmethod
    def heading_xxl() -> Dict:
        """Extra large heading"""
        return {
            "font_size": Typography.FONT_SIZE_XXL,
            "font_weight": Typography.FONT_WEIGHT_BOLD,
            "line_height": Typography.LINE_HEIGHT_TIGHT
        }

    @staticmethod
    def heading_xl() -> Dict:
        """Large heading"""
        return {
            "font_size": Typography.FONT_SIZE_XL,
            "font_weight": Typography.FONT_WEIGHT_BOLD,
            "line_height": Typography.LINE_HEIGHT_TIGHT
        }

    @staticmethod
    def heading_lg() -> Dict:
        """Medium heading"""
        return {
            "font_size": Typography.FONT_SIZE_LG,
            "font_weight": Typography.FONT_WEIGHT_SEMIBOLD,
            "line_height": Typography.LINE_HEIGHT_NORMAL
        }

    @staticmethod
    def body() -> Dict:
        """Body text"""
        return {
            "font_size": Typography.FONT_SIZE_BASE,
            "font_weight": Typography.FONT_WEIGHT_NORMAL,
            "line_height": Typography.LINE_HEIGHT_NORMAL
        }

    @staticmethod
    def caption() -> Dict:
        """Caption text"""
        return {
            "font_size": Typography.FONT_SIZE_SM,
            "font_weight": Typography.FONT_WEIGHT_NORMAL,
            "line_height": Typography.LINE_HEIGHT_NORMAL
        }


# ========================================
# SPACING & LAYOUT
# ========================================

class Spacing:
    """
    Spacing system (based on 8px grid)
    ফাঁকা জায়গা সিস্টেম
    """

    XS = 4      # Extra small
    SM = 8      # Small
    MD = 16     # Medium
    LG = 24     # Large
    XL = 32     # Extra large
    XXL = 48    # Extra extra large
    XXXL = 64   # Huge

    @staticmethod
    def padding(size: str) -> int:
        """Get padding value"""
        sizes = {
            "xs": Spacing.XS,
            "sm": Spacing.SM,
            "md": Spacing.MD,
            "lg": Spacing.LG,
            "xl": Spacing.XL,
            "xxl": Spacing.XXL,
            "xxxl": Spacing.XXXL
        }
        return sizes.get(size, Spacing.MD)

    @staticmethod
    def margin(size: str) -> int:
        """Get margin value"""
        return Spacing.padding(size)


# ========================================
# BORDERS & SHADOWS
# ========================================

class Effects:
    """
    Visual effects - borders, shadows, radius
    ভিজ্যুয়াল এফেক্টস
    """

    # Border radius
    RADIUS_NONE = 0
    RADIUS_SM = 4
    RADIUS_MD = 8
    RADIUS_LG = 12
    RADIUS_XL = 16
    RADIUS_FULL = 999

    # Border width
    BORDER_THIN = 1
    BORDER_NORMAL = 2
    BORDER_THICK = 3

    # Shadows
    SHADOW_NONE = "0px 0px 0px rgba(0,0,0,0)"
    SHADOW_SM = "0px 1px 2px rgba(0,0,0,0.05)"
    SHADOW_MD = "0px 4px 6px rgba(0,0,0,0.1)"
    SHADOW_LG = "0px 10px 15px rgba(0,0,0,0.15)"
    SHADOW_XL = "0px 20px 25px rgba(0,0,0,0.20)"

    # Hover effects
    HOVER_LIFT = "transform: translateY(-2px); box-shadow: 0px 8px 12px rgba(0,0,0,0.15);"
    HOVER_SCALE = "transform: scale(1.05);"

    @staticmethod
    def button_style(variant: str = "primary") -> Dict:
        """Get button styles"""
        styles = {
            "primary": {
                "background": Colors.PRIMARY,
                "color": Colors.TEXT_WHITE,
                "border": f"{Effects.BORDER_NORMAL}px solid {Colors.PRIMARY}",
                "border_radius": Effects.RADIUS_MD,
                "padding": f"{Spacing.SM}px {Spacing.MD}px",
                "shadow": Effects.SHADOW_SM,
                "font_weight": Typography.FONT_WEIGHT_SEMIBOLD
            },
            "secondary": {
                "background": Colors.BG_LIGHT,
                "color": Colors.PRIMARY,
                "border": f"{Effects.BORDER_NORMAL}px solid {Colors.PRIMARY}",
                "border_radius": Effects.RADIUS_MD,
                "padding": f"{Spacing.SM}px {Spacing.MD}px",
                "shadow": Effects.SHADOW_SM
            },
            "danger": {
                "background": Colors.ERROR,
                "color": Colors.TEXT_WHITE,
                "border": f"{Effects.BORDER_NORMAL}px solid {Colors.ERROR}",
                "border_radius": Effects.RADIUS_MD,
                "padding": f"{Spacing.SM}px {Spacing.MD}px",
                "shadow": Effects.SHADOW_SM
            }
        }
        return styles.get(variant, styles["primary"])


# ========================================
# ICONS
# ========================================

class Icons:
    """
    Icon system - Unicode symbols from Material Design & Feather
    আইকন সিস্টেম
    """

    # Navigation icons
    ICON_HOME = "🏠"
    ICON_DASHBOARD = "📊"
    ICON_MENU = "☰"
    ICON_BACK = "◀"
    ICON_FORWARD = "▶"

    # Business icons
    ICON_PRODUCT = "📦"
    ICON_CUSTOMER = "👥"
    ICON_SALE = "💰"
    ICON_EXPENSE = "💸"
    ICON_REPORT = "📈"
    ICON_INVOICE = "🧾"

    # System icons
    ICON_SETTINGS = "⚙️"
    ICON_LOCK = "🔒"
    ICON_USER = "👤"
    ICON_LOGOUT = "🚪"
    ICON_SEARCH = "🔍"
    ICON_ADD = "➕"
    ICON_EDIT = "✏️"
    ICON_DELETE = "🗑️"
    ICON_SAVE = "💾"

    # Status icons
    ICON_SUCCESS = "✅"
    ICON_ERROR = "❌"
    ICON_WARNING = "⚠️"
    ICON_INFO = "ℹ️"
    ICON_LOADING = "⌛"

    # Action icons
    ICON_DOWNLOAD = "⬇️"
    ICON_UPLOAD = "⬆️"
    ICON_PRINT = "🖨️"
    ICON_SHARE = "📤"
    ICON_REFRESH = "🔄"

    # Feature icons
    ICON_SERVICE = "🔧"
    ICON_WARRANTY = "🛡️"
    ICON_QUOTATION = "📋"
    ICON_LOYALTY = "⭐"

    @staticmethod
    def get_icon(feature: str) -> str:
        """Get icon for feature"""
        icon_map = {
            "home": Icons.ICON_HOME,
            "dashboard": Icons.ICON_DASHBOARD,
            "product": Icons.ICON_PRODUCT,
            "customer": Icons.ICON_CUSTOMER,
            "sale": Icons.ICON_SALE,
            "expense": Icons.ICON_EXPENSE,
            "report": Icons.ICON_REPORT,
            "service": Icons.ICON_SERVICE,
            "warranty": Icons.ICON_WARRANTY,
            "quotation": Icons.ICON_QUOTATION,
            "settings": Icons.ICON_SETTINGS,
            "logout": Icons.ICON_LOGOUT
        }
        return icon_map.get(feature, Icons.ICON_DASHBOARD)


# ========================================
# COMPONENT STYLES
# ========================================

class ComponentStyles:
    """
    Pre-defined component styles
    প্রি-ডিফাইনড কম্পোনেন্ট স্টাইল
    """

    @staticmethod
    def card() -> Dict:
        """Card component style"""
        return {
            "background": Colors.BG_LIGHTER,
            "border_radius": Effects.RADIUS_MD,
            "padding": Spacing.MD,
            "shadow": Effects.SHADOW_MD,
            "border": f"{Effects.BORDER_THIN}px solid #E5E7EB"
        }

    @staticmethod
    def input() -> Dict:
        """Input field style"""
        return {
            "background": Colors.BG_LIGHTER,
            "border": f"{Effects.BORDER_NORMAL}px solid #D1D5DB",
            "border_radius": Effects.RADIUS_SM,
            "padding": f"{Spacing.SM}px {Spacing.MD}px",
            "font_size": Typography.FONT_SIZE_BASE,
            "color": Colors.TEXT_DARK
        }

    @staticmethod
    def header() -> Dict:
        """Header/Navbar style"""
        return {
            "background": Colors.PRIMARY_DARK,
            "color": Colors.TEXT_WHITE,
            "padding": f"{Spacing.SM}px {Spacing.LG}px",
            "shadow": Effects.SHADOW_LG
        }

    @staticmethod
    def sidebar() -> Dict:
        """Sidebar style"""
        return {
            "background": Colors.PRIMARY_DARK,
            "color": Colors.TEXT_WHITE,
            "width": 260,
            "padding": Spacing.MD
        }

    @staticmethod
    def modal() -> Dict:
        """Modal/Dialog style"""
        return {
            "background": Colors.BG_LIGHTER,
            "border_radius": Effects.RADIUS_LG,
            "shadow": Effects.SHADOW_XL,
            "padding": Spacing.LG,
            "border": f"{Effects.BORDER_THIN}px solid #E5E7EB"
        }


# ========================================
# THEME CONFIGURATION
# ========================================

class Theme:
    """
    Complete theme configuration
    সম্পূর্ণ থিম কনফিগারেশন
    """

    LIGHT = {
        "name": "light",
        "primary": Colors.PRIMARY,
        "primary_dark": Colors.PRIMARY_DARK,
        "background": Colors.BG_LIGHT,
        "surface": Colors.BG_LIGHTER,
        "text": Colors.TEXT_DARK,
        "text_secondary": Colors.TEXT_MEDIUM,
        "sidebar": "#1e3a5f", "sidebar_text": "#ffffff",
        "card_bg": Colors.BG_LIGHTER, "border": "#d3e0ee"
    }

    DARK = {
        "name": "dark",
        "primary": Colors.PRIMARY_LIGHT,
        "primary_dark": Colors.PRIMARY_DARK,
        "background": Colors.BG_DARKER,
        "surface": Colors.BG_DARK,
        "text": Colors.TEXT_WHITE,
        "text_secondary": Colors.TEXT_LIGHT,
        "sidebar": Colors.BG_DARKER, "sidebar_text": Colors.TEXT_WHITE,
        "card_bg": Colors.BG_DARK, "border": "#374151"
    }

    PROFESSIONAL = {
        "name": "professional",
        "primary": Colors.PRIMARY,
        "primary_dark": Colors.PRIMARY_DARK,
        "accent": Colors.PRIMARY_DARK_ACCENT,
        "background": Colors.BG_LIGHT,
        "surface": Colors.BG_LIGHTER,
        "text": Colors.TEXT_DARK,
        "success": Colors.SUCCESS,
        "warning": Colors.WARNING,
        "error": Colors.ERROR
    }

    @staticmethod
    def get_theme(name: str = "professional") -> Dict:
        """Get theme by name"""
        themes = {
            "light": Theme.LIGHT,
            "dark": Theme.DARK,
            "professional": Theme.PROFESSIONAL
        }
        return themes.get(name, Theme.PROFESSIONAL)


if __name__ == "__main__":
    print("🎨 Modern UI Design System - SmartShop POS")
    print("=" * 60)

    print("\n📋 Color Palette:")
    print(f"  Primary Dark: {Colors.PRIMARY_DARK}")
    print(f"  Primary: {Colors.PRIMARY}")
    print(f"  Success: {Colors.SUCCESS}")
    print(f"  Error: {Colors.ERROR}")

    print("\n📝 Typography:")
    print(f"  Heading XXL: {Typography.heading_xxl()}")
    print(f"  Body: {Typography.body()}")

    print("\n🎯 Icons:")
    print(f"  Dashboard: {Icons.get_icon('dashboard')}")
    print(f"  Product: {Icons.get_icon('product')}")
    print(f"  Customer: {Icons.get_icon('customer')}")

    print("\n✅ Design system loaded successfully!")
