"""Dashboard must SHOW all features, not just 0 metrics.

Owner ran the Windows exe: login OK, app opened, but no features were
visible — the main area had only metrics/empty transactions and the
18-item sidebar overflowed with no scrollbar, so bottom items were
unreachable.  These tests pin the fix:

* a prominent Bangla feature-card grid near the top of the dashboard
  with a big clickable button for every section, and
* a compact, scrollable sidebar menu (scrollbar + mousewheel) where
  all 18 items stay reachable.

Pure/source tests run anywhere; Tk tests skip without a display — run
the full set under xvfb:
    xvfb-run -a python3 -m unittest test_dashboard_features_visible -v

Uses only a temporary database and theme-preference file, never the
real shop DB or the owner's real preference.  No fake data.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("ENVIRONMENT", "test")
_TMP_ROOT = tempfile.mkdtemp(prefix="smartshop_features_")
os.environ.setdefault("DATABASE_PATH", os.path.join(_TMP_ROOT, "test.db"))
os.environ.setdefault("DATABASE_BACKUP_PATH",
                      os.path.join(_TMP_ROOT, "backups"))
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from ui import ui_theme  # noqa: E402

# Every section the owner must see as a feature card on the dashboard.
FEATURE_SECTIONS = [
    "Sales", "Products", "Customers", "Quotations", "Services",
    "Warranty", "Loyalty", "Expenses", "Reports", "Orders",
    "Payments", "SMS", "AI", "Cloud", "Backup", "Settings", "Users",
]

# Sidebar keeps all 18 items (Dashboard + the 17 sections, AI/Cloud
# under their menu names).
MENU_LABELS = [
    "Dashboard", "Sales", "Products", "Customers", "Reports",
    "Services", "Quotations", "Payments", "AI Assistant", "SMS",
    "Users", "Orders", "Cloud Sync", "Backup", "Settings",
    "Warranty", "Expenses", "Loyalty",
]


class FeatureGridSourceTests(unittest.TestCase):
    """Headless-safe: the wiring exists in the shipped source."""

    @classmethod
    def setUpClass(cls):
        cls.source = (ROOT / "ui" / "ui_professional_dashboard_v2.py") \
            .read_text(encoding="utf-8")

    def test_every_section_has_a_bangla_label(self):
        for section in FEATURE_SECTIONS:
            label = ui_theme.menu_label(section)
            self.assertNotEqual(label, section, section)
            # English name retained so nothing familiar disappears.
            self.assertTrue(any(ord(ch) > 0x900 for ch in label), label)

    def test_feature_grid_lists_every_section_and_opens_it(self):
        for section in FEATURE_SECTIONS:
            self.assertIn(f'"{section}"', self.source, section)
        # Cards use the Bangla label and route through open_section()
        # (permission gate inside), never a dead/placeholder command.
        self.assertIn("menu_label(section)", self.source)
        self.assertIn("self.open_section(s)", self.source)
        self.assertIn("সব ফিচার (All Features)", self.source)
        # Grid sits before the metrics, and metrics/transactions stay.
        self.assertLess(self.source.index("সব ফিচার"),
                        self.source.index("# Key metrics"))
        self.assertIn("Recent Transactions", self.source)
        self.assertIn("Daily Summary", self.source)

    def test_sidebar_is_compact_and_scrollable(self):
        self.assertIn("tk.Scrollbar", self.source)
        self.assertIn("yscrollcommand", self.source)
        self.assertIn("<MouseWheel>", self.source)
        self.assertIn("<Button-4>", self.source)   # Linux wheel up
        self.assertIn("<Button-5>", self.source)   # Linux wheel down
        self.assertIn("yview_scroll", self.source)
        self.assertIn("itemconfigure(menu_window, width=event.width)",
                      self.source)                  # canvas width sync
        self.assertIn("pady=7", self.source)        # compact menu rows
        for label in MENU_LABELS:
            self.assertIn(f'("{label}"', self.source, label)


def _make_root(test):
    try:
        import tkinter as tk
        root = tk.Tk()
    except Exception as exc:  # no display
        test.skipTest(f"no display: {exc}")
    root.withdraw()
    return root


class DashboardFeaturesVisibleTkTests(unittest.TestCase):
    """xvfb-guarded: real widgets, Admin user, nothing dropped."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.pref_path = Path(cls._tmp.name) / "ui_theme.json"
        from db import DatabaseManager
        cls.db = DatabaseManager(
            db_path=str(Path(cls._tmp.name) / "test.db"))
        import db as dbmod
        cls._prev_legacy = dbmod._legacy_db_instance
        dbmod._legacy_db_instance = cls.db

    @classmethod
    def tearDownClass(cls):
        import db as dbmod
        dbmod._legacy_db_instance = cls._prev_legacy
        cls.db.close()
        cls._tmp.cleanup()

    def setUp(self):
        self.root = _make_root(self)
        patcher = mock.patch.object(
            ui_theme, "default_preference_path",
            return_value=self.pref_path)
        patcher.start()
        self.addCleanup(patcher.stop)
        ui_theme.save_theme_preference("professional", self.pref_path)
        self.addCleanup(self._destroy_root)
        from ui.ui_professional_dashboard_v2 import ProfessionalDashboard
        self.dash = ProfessionalDashboard(
            self.root, {"username": "owner", "full_name": "Owner",
                        "role": "Admin"})
        self.root.update_idletasks()

    def _destroy_root(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def _button_texts(self, widget):
        texts = []
        for child in widget.winfo_children():
            try:
                if child.winfo_class() in ("Button", "TButton"):
                    texts.append(child.cget("text"))
            except Exception:
                pass
            texts.extend(self._button_texts(child))
        return texts

    def test_feature_card_for_every_section_in_main_area(self):
        # Search the main content area only: cards must be visible
        # there, not merely present in the sidebar.
        texts = self._button_texts(self.dash.content_frame)
        for section in FEATURE_SECTIONS:
            self.assertIn(ui_theme.menu_label(section), texts, section)
        self.assertEqual(set(self.dash.feature_buttons),
                         set(FEATURE_SECTIONS))

    def test_feature_card_click_routes_to_open_section(self):
        with mock.patch.object(self.dash, "open_section") as opener:
            self.dash.feature_buttons["Sales"].invoke()
            opener.assert_called_once_with("Sales")
            self.dash.feature_buttons["Users"].invoke()
            opener.assert_called_with("Users")

    def test_sidebar_menu_all_18_items_and_scrollable(self):
        self.assertGreaterEqual(len(self.dash.menu_buttons), 18)
        menu_texts = [btn.cget("text") for btn in self.dash.menu_buttons]
        for label in MENU_LABELS:
            self.assertIn(ui_theme.menu_label(label), menu_texts, label)
        # Visible scrollbar wired to the canvas both ways.
        self.assertTrue(self.dash.menu_scrollbar.winfo_exists())
        self.assertTrue(self.dash.menu_canvas.cget("yscrollcommand"))
        self.assertTrue(self.dash.menu_scrollbar.cget("command"))
        # Mousewheel bound on canvas and on menu buttons themselves.
        self.assertTrue(self.dash.menu_canvas.bind("<MouseWheel>"))
        for btn in self.dash.menu_buttons:
            self.assertTrue(btn.bind("<MouseWheel>"))
            self.assertTrue(btn.bind("<Button-5>"))

    def test_metrics_and_transactions_still_present(self):
        # The grid is added on top; nothing below it was dropped.
        labels = []

        def collect(widget):
            for child in widget.winfo_children():
                try:
                    if child.winfo_class() == "Label":
                        labels.append(child.cget("text"))
                except Exception:
                    pass
                collect(child)

        collect(self.dash.content_frame)
        joined = " | ".join(labels)
        self.assertIn("সব ফিচার (All Features)", joined)
        self.assertIn("মোট বিক্রয় (Total Sales)", joined)
        self.assertIn("সাম্প্রতিক লেনদেন (Recent Transactions)", joined)
        self.assertIn("আজকের সারসংক্ষেপ (Daily Summary)", joined)


if __name__ == "__main__":
    unittest.main()
