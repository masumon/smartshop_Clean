"""Step 11 UI/UX tests: theme layer, Bangla menus, fast sales, honesty.

Pure tests run anywhere; Tk tests skip without a display — run the full
set under xvfb:  xvfb-run -a python3 -m unittest test_step11_ui -v

Uses only a temporary database, never the real shop DB, and a temporary
theme-preference file, never the owner's real preference.
"""
import ast
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("ENVIRONMENT", "test")
_TMP_ROOT = tempfile.mkdtemp(prefix="smartshop_step11_")
os.environ.setdefault("DATABASE_PATH", os.path.join(_TMP_ROOT, "test.db"))
os.environ.setdefault("DATABASE_BACKUP_PATH",
                      os.path.join(_TMP_ROOT, "backups"))
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from ui import ui_theme  # noqa: E402


class ThemePureTests(unittest.TestCase):
    def test_normalize_and_toggle(self):
        self.assertEqual(ui_theme.normalize_theme_name("DARK"), "dark")
        self.assertEqual(ui_theme.normalize_theme_name("ডার্ক"), "dark")
        self.assertEqual(ui_theme.normalize_theme_name("bogus"),
                         "professional")
        self.assertEqual(ui_theme.normalize_theme_name(None),
                         "professional")
        self.assertEqual(ui_theme.toggled_theme("dark"), "professional")
        self.assertEqual(ui_theme.toggled_theme("light"), "dark")
        self.assertIn("ডার্ক", ui_theme.theme_toggle_label("professional"))
        self.assertIn("লাইট", ui_theme.theme_toggle_label("dark"))

    def test_palettes_complete_and_readable(self):
        keys = {"sidebar", "sidebar_hover", "sidebar_text", "main_bg",
                "card_bg", "primary", "primary_text", "success",
                "warning", "danger", "info", "text_dark", "text_light",
                "border", "input_bg"}
        for name in ui_theme.THEME_NAMES:
            palette = ui_theme.palette_for(name)
            self.assertTrue(keys <= set(palette), name)
            # Body text and sidebar text meet WCAG AA (4.5:1).
            self.assertGreaterEqual(
                ui_theme.contrast_ratio(palette["text_dark"],
                                        palette["card_bg"]), 4.5, name)
            self.assertGreaterEqual(
                ui_theme.contrast_ratio(palette["sidebar_text"],
                                        palette["sidebar"]), 4.5, name)
            # Bold button text on primary: at least large-text AA (3:1).
            self.assertGreaterEqual(
                ui_theme.contrast_ratio(palette["primary_text"],
                                        palette["primary"]), 3.0, name)
        # Palette copies are independent.
        ui_theme.palette_for("dark")["primary"] = "#000000"
        self.assertNotEqual(ui_theme.palette_for("dark")["primary"],
                            "#000000")

    def test_preference_roundtrip_and_corrupt_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "ui_theme.json"
            self.assertTrue(ui_theme.save_theme_preference("dark", path))
            self.assertEqual(ui_theme.load_theme_preference(path), "dark")
            path.write_text("{corrupt", encoding="utf-8")
            with mock.patch.dict(os.environ,
                                 {"SMARTSHOP_UI_THEME": "light"}):
                self.assertEqual(ui_theme.load_theme_preference(path),
                                 "light")
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("SMARTSHOP_UI_THEME", None)
                self.assertEqual(
                    ui_theme.load_theme_preference(Path(tmp) / "nope.json"),
                    "professional")

    def test_responsive_helpers(self):
        self.assertEqual(ui_theme.clamped_geometry(1920, 1080, 1600, 900),
                         (1600, 900))
        w, h = ui_theme.clamped_geometry(1024, 600, 1600, 900)
        self.assertLessEqual(w, 1024)
        self.assertLessEqual(h, 600)
        w, h = ui_theme.clamped_geometry(800, 480, 1200, 700)
        self.assertLessEqual((w, h), (800, 480))
        self.assertEqual(ui_theme.sidebar_width_for(800), 190)
        self.assertEqual(ui_theme.sidebar_width_for(1100), 225)
        self.assertEqual(ui_theme.sidebar_width_for(1600), 260)

    def test_bangla_labels_cover_every_section(self):
        from ui.ui_base_dashboard import BaseDashboard
        for section in BaseDashboard.SECTION_WINDOWS:
            label = ui_theme.menu_label(section)
            self.assertNotEqual(label, section, section)
            self.assertTrue(any('\u0980' <= ch <= '\u09ff'
                                for ch in label), section)
        for extra in ("Dashboard", "Analytics", "Sales Analytics",
                      "Performance", "AI Assistant"):
            self.assertNotEqual(ui_theme.menu_label(extra), extra)
        # English name retained so nothing familiar disappears.
        self.assertIn("Sales", ui_theme.menu_label("Sales"))
        self.assertIn("Quotations", ui_theme.menu_label("Quotations"))
        self.assertEqual(ui_theme.menu_label("অজানা"), "অজানা")

    def test_connection_status_is_honest(self):
        text, _ = ui_theme.connection_status(None)
        self.assertIn("সংযোগ বাকি", text)
        self.assertIn("অফলাইনে বিক্রয় চলবে", text)
        text, colour = ui_theme.connection_status(
            {"engine_available": False, "pending": 3})
        self.assertIn("সংযোগ বাকি", text)
        self.assertNotIn("অনলাইন —", text)
        text, colour = ui_theme.connection_status(
            {"engine_available": True, "kill_switch": True})
        self.assertIn("কিল-সুইচ", text)
        self.assertEqual(colour, "danger")
        text, _ = ui_theme.connection_status(
            {"engine_available": True, "pending": 2, "failed": 0})
        self.assertIn("সিঙ্ক বাকি: 2টি", text)
        text, colour = ui_theme.connection_status(
            {"engine_available": True, "pending": 0, "failed": 1,
             "dead": 1})
        self.assertIn("2টি ব্যর্থ", text)
        text, colour = ui_theme.connection_status(
            {"engine_available": True, "pending": 0, "failed": 0,
             "last_sync_at": "2026-12-11 10:00"})
        self.assertIn("সিঙ্ক হয়েছে", text)
        self.assertEqual(colour, "success")

    def test_pending_message_wording(self):
        msg = ui_theme.pending_message("পেমেন্ট")
        self.assertIn("সংযোগ বাকি", msg)
        self.assertIn("ভুয়া তথ্য", msg)


class NoDeadButtonsTests(unittest.TestCase):
    """Every Button in ui/ + main.py carries a real command."""

    def test_all_buttons_have_commands(self):
        offenders = []
        files = sorted((ROOT / "ui").glob("*.py")) + [ROOT / "main.py"]
        for path in files:
            tree = ast.parse(path.read_text(encoding="utf-8",
                                            errors="replace"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                name = getattr(node.func, "attr",
                               getattr(node.func, "id", ""))
                if name not in ("Button", "TButton"):
                    continue
                keywords = {kw.arg: kw.value for kw in node.keywords}
                if "command" not in keywords:
                    offenders.append(f"{path.name}:{node.lineno}")
                elif isinstance(keywords["command"], ast.Constant) \
                        and keywords["command"].value is None:
                    offenders.append(f"{path.name}:{node.lineno} None")
        self.assertEqual(offenders, [])

    def test_main_selection_is_bangla_and_keyboard_driven(self):
        source = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("ড্যাশবোর্ড বেছে নিন", source)
        self.assertIn("'<Key-1>'", source)
        self.assertIn("'<Key-2>'", source)
        self.assertIn("load_theme_preference", source)


def _make_root(test):
    try:
        import tkinter as tk
        root = tk.Tk()
    except Exception as exc:  # no display
        test.skipTest(f"no display: {exc}")
    root.withdraw()
    return root


class TkStep11Tests(unittest.TestCase):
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
        cls.db.execute(
            "INSERT INTO products (name, sale_price, purchase_price,"
            " stock_quantity, barcode) VALUES ('কলম Pen', 100, 60, 10,"
            " '12345')")
        cls.db.execute(
            "INSERT INTO products (name, sale_price, purchase_price,"
            " stock_quantity, barcode) VALUES ('খাতা', 50, 30, 5, NULL)")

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
        # Each GUI test starts from the shipped default look.
        ui_theme.save_theme_preference("professional", self.pref_path)
        self.addCleanup(self._destroy_root)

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

    def test_ttk_theme_touch_sizes(self):
        from tkinter import ttk
        palette = ui_theme.apply_ttk_theme(self.root, "dark")
        self.assertEqual(palette["main_bg"], "#111827")
        style = ttk.Style(self.root)
        self.assertEqual(int(style.lookup("Treeview", "rowheight")), 30)
        ui_theme.apply_ttk_theme(self.root, "professional")

    def test_professional_dashboard_bangla_status_and_dark_toggle(self):
        from ui.ui_professional_dashboard_v2 import ProfessionalDashboard
        dash = ProfessionalDashboard(
            self.root, {"username": "admin", "full_name": "Admin",
                        "role": "Admin"})
        self.root.update_idletasks()
        texts = self._button_texts(self.root)
        joined = " | ".join(texts)
        for needle in ("বিক্রয় (Sales)", "পণ্য (Products)",
                       "কোটেশন (Quotations)", "সেটিংস (Settings)",
                       "লগআউট", "ডার্ক মোড"):
            self.assertIn(needle, joined)
        self.assertIn("সিঙ্ক", dash.connection_label.cget("text"))
        self.assertTrue(self.root.bind("<F2>"))
        self.assertTrue(self.root.bind("<F5>"))
        menu_count = len(texts)
        self.assertEqual(dash.toggle_theme(), "dark")
        self.root.update_idletasks()
        dark_texts = self._button_texts(self.root)
        self.assertEqual(len(dark_texts), menu_count)  # nothing dropped
        self.assertIn("লাইট মোড", " | ".join(dark_texts))
        self.assertEqual(ui_theme.load_theme_preference(self.pref_path),
                         "dark")
        self.assertEqual(dash.toggle_theme(), "professional")

    def test_analytics_dashboard_dark_keeps_menu(self):
        from ui.ui_analytics_dashboard_v2 import (
            ProfessionalAnalyticsDashboard)
        dash = ProfessionalAnalyticsDashboard(
            self.root, {"username": "admin", "role": "Admin"})
        # Force dark through the same toggle a user taps.
        if dash.theme_name != "dark":
            dash.toggle_theme()
        self.root.update_idletasks()
        joined = " | ".join(self._button_texts(self.root))
        self.assertIn("অ্যানালিটিক্স", joined)
        self.assertIn("পেমেন্ট (Payments)", joined)
        self.assertEqual(dash.COLORS["main_bg"], "#111827")

    def test_login_password_toggle_and_theme_keeps_username(self):
        from ui.ui_login import LoginWindow
        login = LoginWindow(theme="professional")
        try:
            login.root.withdraw()
            login.username_entry.insert(0, "cashier1")
            login.password_entry.insert(0, "secret")
            self.assertEqual(login.password_entry.cget("show"), "•")
            self.assertTrue(login.toggle_password_visibility())
            self.assertEqual(login.password_entry.cget("show"), "")
            self.assertFalse(login.toggle_password_visibility())
            self.assertEqual(login.toggle_theme(), "dark")
            self.assertEqual(login.username_entry.get(), "cashier1")
            self.assertEqual(login.password_entry.get(), "")  # never kept
            joined = " | ".join(self._button_texts(login.root))
            self.assertIn("পাসওয়ার্ড দেখান", joined)
            self.assertIn("লগইন করুন", joined)
        finally:
            login.root.destroy()

    def test_sales_barcode_scan_fast_path(self):
        from ui.ui_sales import SalesWindow
        win = SalesWindow(self.root)
        self.root.update_idletasks()
        win.load_products()
        self.assertEqual(len(win.product_tree.get_children()), 2)
        # Scanner: code + Enter adds exactly that product, no popup.
        win.barcode_var.set("12345")
        self.assertTrue(win.scan_barcode())
        items = win.cart.get_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["product_name"], "কলম Pen")
        self.assertEqual(win.barcode_var.get(), "")  # ready for next
        self.assertIn("কার্টে যোগ হয়েছে", win.status_label.cget("text"))
        # Unknown barcode: honest status, cart unchanged.
        win.barcode_var.set("99999")
        self.assertFalse(win.scan_barcode())
        self.assertEqual(len(win.cart.get_items()), 1)
        self.assertIn("পাওয়া যায়নি", win.status_label.cget("text"))
        # Cached search filters without a DB round-trip per keystroke.
        win.product_search_var.set("খাতা")
        win.search_products()
        self.assertEqual(len(win.product_tree.get_children()), 1)
        win.product_search_var.set("")
        win.search_products()
        self.assertEqual(len(win.product_tree.get_children()), 2)
        # Keyboard shortcuts are really bound.
        self.assertTrue(win.window.bind("<F9>"))
        self.assertTrue(win.window.bind("<F2>"))
        win.window.destroy()

    def test_ui_common_refuses_dead_button_and_pending_is_real(self):
        from ui import ui_common
        with self.assertRaises(ValueError):
            ui_common.create_button_frame(self.root, [("মৃত", None)])
        frame = ui_common.create_button_frame(
            self.root, [("সংযোগ বাকি", ui_common.pending_command("টেস্ট"))])
        self.assertEqual(len(self._button_texts(frame)), 1)
        pill = ui_common.create_status_pill(self.root, "professional")
        self.assertIn("সিঙ্ক", pill.cget("text"))
        self.assertIn("সিঙ্ক", pill.refresh())


if __name__ == "__main__":
    unittest.main()
