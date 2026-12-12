"""Login flow + Analytics dashboard menu completeness.

Regression: the owner logged in, picked the Analytics dashboard from
the selection window, and saw only 9 menu items — it looked like the
app had no features. Fixes covered here:

* main() goes straight to ProfessionalDashboard (no selection window
  in the main flow), while show_dashboard_selection stays defined and
  exported, and ProfessionalAnalyticsDashboard stays importable.
* The Analytics dashboard menu carries ALL sections (same as the
  Professional dashboard) plus its original analytics entries, in a
  scrollable menu, with a readable sidebar_text colour.

Pure tests run anywhere; Tk tests skip without a display — run the
full set under xvfb:
    xvfb-run -a python3 -m unittest test_dashboard_analytics_menu -v

Uses only a temporary database (or $DATABASE_PATH when provided),
never the real shop DB, and a temporary theme-preference file.
"""
import ast
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("ENVIRONMENT", "test")
_TMP_ROOT = tempfile.mkdtemp(prefix="smartshop_analytics_menu_")
os.environ.setdefault("DATABASE_PATH", os.path.join(_TMP_ROOT, "test.db"))
os.environ.setdefault("DATABASE_BACKUP_PATH",
                      os.path.join(_TMP_ROOT, "backups"))
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

# Every section the Professional dashboard offers, plus the original
# analytics-only entries that must not be dropped. English name is
# kept in brackets by ui_theme.menu_label, so match on that.
EXPECTED_MENU_NEEDLES = (
    "(Dashboard)", "(Analytics)",
    "(Sales)", "Sales Analytics",
    "(Products)", "Product Analytics",
    "(Customers)", "Customer Analytics",
    "(Reports)", "Revenue Trends", "Performance", "Inventory",
    "(Services)", "(Quotations)", "(Payments)", "AI Assistant",
    "(SMS)", "(Users)", "(Orders)", "Cloud Sync", "(Backup)",
    "(Settings)", "(Warranty)", "(Expenses)", "(Loyalty)",
)


class MainFlowPureTests(unittest.TestCase):
    def test_main_goes_straight_to_professional_dashboard(self):
        tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
        funcs = {node.name: node for node in tree.body
                 if isinstance(node, ast.FunctionDef)}
        # Selection helper still defined (tests/reuse may import it)…
        self.assertIn("show_dashboard_selection", funcs)
        # …but main() must not call it; it opens Professional directly.
        called = {node.func.id for node in ast.walk(funcs["main"])
                  if isinstance(node, ast.Call)
                  and isinstance(node.func, ast.Name)}
        self.assertNotIn("show_dashboard_selection", called)
        self.assertIn("ProfessionalDashboard", called)

    def test_selection_and_analytics_stay_importable(self):
        import main as app_main
        self.assertTrue(callable(app_main.show_dashboard_selection))
        self.assertIn("show_dashboard_selection", app_main.__all__)
        from ui.ui_analytics_dashboard_v2 import (
            ProfessionalAnalyticsDashboard)
        self.assertIsNotNone(ProfessionalAnalyticsDashboard)

    def test_analytics_colors_have_readable_sidebar_text(self):
        from ui import ui_theme
        from ui.ui_analytics_dashboard_v2 import (
            ProfessionalAnalyticsDashboard)
        dash = ProfessionalAnalyticsDashboard.__new__(
            ProfessionalAnalyticsDashboard)
        dash.theme_name = "professional"  # light-blue sidebar
        colors = dash.get_colors()
        self.assertIn("sidebar_text", colors)
        self.assertGreaterEqual(
            ui_theme.contrast_ratio(colors["sidebar_text"],
                                    colors["sidebar"]), 4.5)


def _make_root(test):
    try:
        import tkinter as tk
        root = tk.Tk()
    except Exception as exc:  # no display
        test.skipTest(f"no display: {exc}")
    root.withdraw()
    return root


class AnalyticsMenuTkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.pref_path = Path(cls._tmp.name) / "ui_theme.json"

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        from ui import ui_theme
        self.root = _make_root(self)
        patcher = mock.patch.object(
            ui_theme, "default_preference_path",
            return_value=self.pref_path)
        patcher.start()
        self.addCleanup(patcher.stop)
        ui_theme.save_theme_preference("professional", self.pref_path)
        self.addCleanup(self._destroy_root)

    def _destroy_root(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def _buttons(self, widget):
        found = []
        for child in widget.winfo_children():
            try:
                if child.winfo_class() in ("Button", "TButton"):
                    found.append(child)
            except Exception:
                pass
            found.extend(self._buttons(child))
        return found

    def test_analytics_dashboard_has_buttons_for_all_sections(self):
        from ui.ui_analytics_dashboard_v2 import (
            ProfessionalAnalyticsDashboard)
        dash = ProfessionalAnalyticsDashboard(
            self.root, {"username": "admin", "full_name": "Admin",
                        "role": "Admin"})
        self.root.update_idletasks()

        menu_buttons = self._buttons(dash.menu_frame)
        joined = " | ".join(btn.cget("text") for btn in menu_buttons)
        for needle in EXPECTED_MENU_NEEDLES:
            self.assertIn(needle, joined)
        self.assertGreaterEqual(len(menu_buttons),
                                len(EXPECTED_MENU_NEEDLES))
        # Compact rows so the long menu stays usable.
        for btn in menu_buttons:
            self.assertEqual(int(btn.cget("pady")), 7, btn.cget("text"))
            self.assertEqual(str(btn.cget("fg")).lower(),
                             dash.COLORS["sidebar_text"].lower())

        # Scrollable menu: scrollbar wired to the canvas, scroll
        # region set, wheel bound on canvas and buttons.
        self.assertTrue(dash.menu_scrollbar.winfo_exists())
        self.assertTrue(dash.menu_canvas.cget("yscrollcommand"))
        self.assertTrue(dash.menu_canvas.cget("scrollregion"))
        self.assertTrue(dash.menu_canvas.bind("<MouseWheel>"))
        self.assertTrue(menu_buttons[0].bind("<MouseWheel>"))
        self.assertTrue(dash.menu_canvas.bind("<Configure>"))


if __name__ == "__main__":
    unittest.main()
