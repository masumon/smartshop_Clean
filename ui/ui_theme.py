"""SmartShop POS - Step 11 UI/UX theme layer (light / dark / professional).

Modernises ON TOP of the existing screens: the palettes keep the colours
the app already ships (sidebar #1a1f36, primary #3b82f6, analytics light
blue stays in that dashboard), and ``apply_ttk_theme`` styles every ttk
widget in the interpreter — so all existing windows (products, customers,
reports, settings, ...) pick up the modern look, larger touch targets and
Bangla-friendly fonts without any screen being rewritten or dropped.

Pure helpers (palette, persistence, responsive sizes, Bangla labels,
online/offline/sync wording, contrast) need no Tk and are unit-tested
headlessly in test_step11_ui.py.  Nothing here fakes a connection state:
when the sync engine is absent the status says সংযোগ বাকি and reminds the
cashier that offline sales keep working.
"""
import json
import os
from pathlib import Path

THEME_NAMES = ("light", "dark", "professional")
DEFAULT_THEME = "professional"
_ENV_VAR = "SMARTSHOP_UI_THEME"

# Existing shipped colours are preserved in light/professional; dark is the
# same hue family on a dark surface.  Keys match BaseDashboard.COLORS plus
# surface/input extras used by the ttk styles.
PALETTES = {
    "professional": {
        "sidebar": "#1a1f36", "sidebar_hover": "#262d45",
        "sidebar_text": "#ffffff",
        "main_bg": "#f5f7fa", "card_bg": "#ffffff", "surface": "#ffffff",
        "primary": "#3b82f6", "primary_text": "#ffffff",
        "success": "#10b981", "warning": "#f59e0b", "danger": "#ef4444",
        "info": "#8b5cf6",
        "text_dark": "#1e293b", "text_light": "#64748b",
        "border": "#e2e8f0", "input_bg": "#ffffff",
    },
    "light": {
        "sidebar": "#1e3a5f", "sidebar_hover": "#2b4c7e",
        "sidebar_text": "#ffffff",
        "main_bg": "#eef4fb", "card_bg": "#ffffff", "surface": "#ffffff",
        "primary": "#2563eb", "primary_text": "#ffffff",
        "success": "#059669", "warning": "#d97706", "danger": "#dc2626",
        "info": "#7c3aed",
        "text_dark": "#17233b", "text_light": "#5b6b82",
        "border": "#d3e0ee", "input_bg": "#ffffff",
    },
    "dark": {
        "sidebar": "#0b1220", "sidebar_hover": "#1c2942",
        "sidebar_text": "#f3f6fc",
        "main_bg": "#111827", "card_bg": "#1f2937", "surface": "#1f2937",
        "primary": "#60a5fa", "primary_text": "#0b1220",
        "success": "#34d399", "warning": "#fbbf24", "danger": "#f87171",
        "info": "#a78bfa",
        "text_dark": "#f3f6fc", "text_light": "#a8b3c5",
        "border": "#374151", "input_bg": "#0f172a",
    },
}

# Simple Bangla first, existing English kept in brackets so no familiar
# menu name disappears.  Covers every dashboard section + analytics menu.
MENU_LABELS_BN = {
    "Dashboard": "🏠 ড্যাশবোর্ড (Dashboard)",
    "Analytics": "📊 অ্যানালিটিক্স (Analytics)",
    "Sales": "🛒 বিক্রয় (Sales)  F2",
    "Sales Analytics": "🛒 বিক্রয় বিশ্লেষণ (Sales Analytics)",
    "Products": "📦 পণ্য (Products)  F3",
    "Product Analytics": "📦 পণ্য বিশ্লেষণ (Product Analytics)",
    "Inventory": "📦 স্টক (Inventory)",
    "Customers": "👥 কাস্টমার (Customers)  F4",
    "Reports": "📈 রিপোর্ট (Reports)",
    "Revenue": "💰 আয় (Revenue)",
    "Revenue Trends": "💰 আয়ের ধারা (Revenue Trends)",
    "Performance": "⭐ পারফরম্যান্স (Performance)",
    "Services": "🔧 সার্ভিস (Services)",
    "Quotations": "📋 কোটেশন (Quotations)",
    "Payments": "💳 পেমেন্ট (Payments)",
    "AI": "🤖 AI সহকারী (AI Assistant)",
    "AI Assistant": "🤖 AI সহকারী (AI Assistant)",
    "SMS": "✉️ এসএমএস (SMS)",
    "Users": "👤 কর্মী (Users)",
    "Orders": "🌐 অনলাইন অর্ডার (Orders)",
    "Cloud": "☁️ ক্লাউড সিঙ্ক (Cloud Sync)",
    "Cloud Sync": "☁️ ক্লাউড সিঙ্ক (Cloud Sync)",
    "Backup": "💾 ব্যাকআপ (Backup)",
    "Settings": "⚙️ সেটিংস (Settings)",
    "Warranty": "🛡️ ওয়ারেন্টি (Warranty)",
    "Expenses": "💸 খরচ (Expenses)",
    "Loyalty": "⭐ লয়্যালটি (Loyalty)",
}

FONT_CANDIDATES = ("Noto Sans Bengali", "Segoe UI", "Hind Siliguri",
                   "SolaimanLipi", "Arial", "DejaVu Sans")


def menu_label(section):
    """Bangla-first label for a section; unknown names pass through."""
    return MENU_LABELS_BN.get(section, section)


def normalize_theme_name(name):
    """'dark'/'light'/'professional' (aliases ok); anything else default."""
    if not isinstance(name, str):
        return DEFAULT_THEME
    key = name.strip().lower()
    aliases = {"ডার্ক": "dark", "লাইট": "light", "প্রফেশনাল": "professional",
               "night": "dark", "day": "light"}
    key = aliases.get(key, key)
    return key if key in PALETTES else DEFAULT_THEME


def palette_for(name):
    """A copy of the palette dict for a theme name."""
    return dict(PALETTES[normalize_theme_name(name)])


def toggled_theme(name):
    """Dark <-> professional (the shipped default look)."""
    return "professional" if normalize_theme_name(name) == "dark" else "dark"


def theme_toggle_label(name):
    """Button text naming the mode a tap will switch TO."""
    return ("☀️ লাইট মোড" if normalize_theme_name(name) == "dark"
            else "🌙 ডার্ক মোড")


def default_preference_path():
    return Path.home() / ".smartshop_pos" / "ui_theme.json"


def load_theme_preference(path=None):
    """Saved theme, else $SMARTSHOP_UI_THEME, else the default.

    Never raises: a corrupt/unreadable preference file just falls back.
    """
    pref = Path(path) if path else default_preference_path()
    try:
        data = json.loads(pref.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("theme"):
            return normalize_theme_name(data["theme"])
    except Exception:
        pass
    return normalize_theme_name(os.environ.get(_ENV_VAR))


def save_theme_preference(name, path=None):
    """Persist the theme choice; returns True on success, never raises."""
    pref = Path(path) if path else default_preference_path()
    try:
        pref.parent.mkdir(parents=True, exist_ok=True)
        pref.write_text(json.dumps(
            {"theme": normalize_theme_name(name)}, ensure_ascii=False),
            encoding="utf-8")
        return True
    except Exception:
        return False


# -- responsive sizing ------------------------------------------------------
def clamped_geometry(screen_w, screen_h, desired_w, desired_h,
                     margin=40, min_w=760, min_h=520):
    """(width, height) fitting the screen: desired size, shrunk to fit,
    never below the usable minimum unless the screen itself is smaller."""
    def fit(screen, desired, minimum):
        screen = int(screen or desired)
        usable = max(320, screen - margin)
        return max(min(desired, usable), min(minimum, usable))
    return (fit(screen_w, desired_w, min_w),
            fit(screen_h, desired_h, min_h))


def sidebar_width_for(window_w):
    """Narrower sidebar on small windows so content keeps room."""
    try:
        width = int(window_w)
    except (TypeError, ValueError):
        return 260
    if width < 900:
        return 190
    if width < 1200:
        return 225
    return 260




# -- honest connection wording ----------------------------------------------
def pending_message(section="এই অংশ"):
    """The one honest 'not connected yet' wording used everywhere."""
    return (f"সংযোগ বাকি / pending — {section} এখনো সংযুক্ত হয়নি।\n"
            "কোনো ভুয়া তথ্য দেখানো হচ্ছে না।")


def connection_status(view):
    """(text, colour-key) for the online/offline/sync pill.

    ``view`` is ui_cloud_sync.get_sync_status_view()'s dict (or None).
    No engine -> সংযোগ বাকি + offline sales still work; never claims
    'online' without the engine reporting it.
    """
    if not isinstance(view, dict):
        return ("⚪ সিঙ্ক: সংযোগ বাকি — অফলাইনে বিক্রয় চলবে", "warning")
    pending = int(view.get("pending") or 0)
    failed = int(view.get("failed") or 0) + int(view.get("dead") or 0)
    if view.get("kill_switch"):
        return ("⛔ সিঙ্ক বন্ধ (কিল-সুইচ) — অফলাইনে বিক্রয় চলবে", "danger")
    if not view.get("engine_available"):
        return ("⚪ সিঙ্ক: সংযোগ বাকি — অফলাইনে বিক্রয় চলবে", "warning")
    if failed:
        return (f"🔴 অনলাইন সিঙ্কে ত্রুটি: {failed}টি ব্যর্থ", "danger")
    if pending:
        return (f"🟡 অনলাইন — সিঙ্ক বাকি: {pending}টি", "warning")
    last = view.get("last_sync_at") or "—"
    return (f"🟢 অনলাইন — সিঙ্ক হয়েছে (শেষ: {last})", "success")


def live_connection_status():
    """connection_status() from the real sync view; never raises."""
    try:
        from ui.ui_cloud_sync import get_sync_status_view
        return connection_status(get_sync_status_view())
    except Exception:
        return connection_status(None)


# -- contrast (WCAG ratio, for tests / palette sanity) ----------------------
def _luminance(hex_colour):
    value = hex_colour.lstrip("#")
    channels = [int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
              for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(foreground, background):
    light, dark = sorted((_luminance(foreground), _luminance(background)),
                         reverse=True)
    return (light + 0.05) / (dark + 0.05)


# -- Tk application ----------------------------------------------------------
def pick_font_family(root=None):
    """First installed Bangla-capable family, else Arial."""
    try:
        import tkinter.font as tkfont
        families = set(tkfont.families(root)) if root is not None else set()
    except Exception:
        families = set()
    for candidate in FONT_CANDIDATES:
        if candidate in families:
            return candidate
    return "Arial"


def apply_ttk_theme(root, theme_name):
    """Style every ttk widget in this interpreter for the theme.

    Touch-friendly: buttons/entries get generous padding, tree rows are
    taller, focus is visible for keyboard users.  Returns the palette.
    Safe to call repeatedly (theme toggle) and on a bare root.
    """
    palette = palette_for(theme_name)
    try:
        from tkinter import ttk
        style = ttk.Style(root)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        family = pick_font_family(root)
        base = (family, 11)
        bold = (family, 11, "bold")
        style.configure(".", font=base, background=palette["main_bg"],
                        foreground=palette["text_dark"],
                        fieldbackground=palette["input_bg"],
                        bordercolor=palette["border"],
                        focuscolor=palette["primary"])
        style.configure("TFrame", background=palette["main_bg"])
        style.configure("TLabel", background=palette["main_bg"],
                        foreground=palette["text_dark"])
        style.configure("TLabelframe", background=palette["main_bg"],
                        foreground=palette["text_dark"],
                        bordercolor=palette["border"])
        style.configure("TLabelframe.Label", font=bold,
                        background=palette["main_bg"],
                        foreground=palette["text_dark"])
        style.configure("TButton", font=bold, padding=(14, 9),
                        background=palette["card_bg"],
                        foreground=palette["text_dark"],
                        bordercolor=palette["border"])
        style.map("TButton",
                  background=[("active", palette["primary"]),
                              ("disabled", palette["border"])],
                  foreground=[("active", palette["primary_text"]),
                              ("disabled", palette["text_light"])])
        style.configure("Accent.TButton", font=(family, 12, "bold"),
                        padding=(18, 12), background=palette["primary"],
                        foreground=palette["primary_text"])
        style.map("Accent.TButton",
                  background=[("active", palette["primary"])],
                  foreground=[("active", palette["primary_text"])])
        style.configure("TEntry", padding=(8, 7), font=(family, 12),
                        fieldbackground=palette["input_bg"],
                        foreground=palette["text_dark"],
                        insertcolor=palette["text_dark"])
        style.configure("TCombobox", padding=(8, 7), font=base,
                        fieldbackground=palette["input_bg"],
                        foreground=palette["text_dark"])
        style.configure("TSpinbox", padding=(8, 7), font=base,
                        fieldbackground=palette["input_bg"],
                        foreground=palette["text_dark"])
        style.configure("Treeview", font=base, rowheight=30,
                        background=palette["card_bg"],
                        foreground=palette["text_dark"],
                        fieldbackground=palette["card_bg"])
        style.configure("Treeview.Heading", font=bold, padding=(6, 8),
                        background=palette["sidebar"],
                        foreground=palette["sidebar_text"])
        style.map("Treeview",
                  background=[("selected", palette["primary"])],
                  foreground=[("selected", palette["primary_text"])])
        style.configure("TNotebook", background=palette["main_bg"])
        style.configure("TNotebook.Tab", font=bold, padding=(14, 8),
                        background=palette["card_bg"],
                        foreground=palette["text_dark"])
        style.map("TNotebook.Tab",
                  background=[("selected", palette["primary"])],
                  foreground=[("selected", palette["primary_text"])])
        style.configure("TCheckbutton", background=palette["main_bg"],
                        foreground=palette["text_dark"], padding=(6, 6))
        style.configure("TRadiobutton", background=palette["main_bg"],
                        foreground=palette["text_dark"], padding=(6, 6))
        style.configure("TScrollbar", background=palette["card_bg"],
                        troughcolor=palette["main_bg"])
        if root is not None:
            root.configure(bg=palette["main_bg"])
    except Exception:
        pass  # styling must never stop the shop opening
    return palette
