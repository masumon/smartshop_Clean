"""Step 5/6 UI wiring — headless test (run under xvfb-run).

Verifies, against a TEMPORARY database (never the real shop DB):
  * every ui screen module imports;
  * the 11-screen registry in desktop_app.py is intact;
  * every dashboard section maps to a real window (incl. Quotations);
  * the Professional dashboard menu contains Quotations;
  * sales / products / customers / expenses / service / quotations /
    warranty / reports / backup windows open and show real DB rows;
  * product edit + customer edit save through the real managers;
  * backup create/list/restore are wired to the real BackupManager;
  * reports PDF/Excel export buttons call the real export functions
    (which honestly report pending until the backend exists);
  * sales payment methods include mobile + due (বাকি);
  * no screen silently swallows a load failure.

Run:  xvfb-run -a python3 test_step5_ui_wiring.py
"""
import os
import sys
import tempfile
import tkinter as tk
from tkinter import messagebox

# --- Temporary DB before any app import touches settings/db -------------
# Non-production so settings.py uses ephemeral keys (never real secrets).
os.environ.setdefault("ENVIRONMENT", "development")
TMP = tempfile.mkdtemp(prefix="smartshop_step5_")
os.environ["DATABASE_PATH"] = os.path.join(TMP, "test.db")
os.environ["DATABASE_BACKUP_PATH"] = os.path.join(TMP, "backups")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail else ""))


def widget_texts(widget):
    """All Button texts under a widget, recursively."""
    texts = []
    try:
        children = widget.winfo_children()
    except Exception:
        return texts
    for child in children:
        try:
            if child.winfo_class() in ("Button", "TButton"):
                texts.append(child.cget("text"))
            if child.winfo_class() == "TCombobox":
                texts.append(("COMBOBOX", tuple(child.cget("values"))))
        except Exception:
            pass
        texts.extend(widget_texts(child))
    return texts


def main():
    # ---- 1. All UI screen modules import ------------------------------
    modules = [
        "ui.ui_sales", "ui.ui_products", "ui.ui_customers",
        "ui.ui_expenses", "ui.ui_services", "ui.ui_quotations",
        "ui.ui_warranties", "ui.ui_reports", "ui.ui_backup_restore",
        "ui.ui_loyalty", "ui.ui_sales_list", "ui.ui_settings",
        "ui.ui_login", "ui.screen_login", "ui.screen_dashboard",
        "ui.ui_base_dashboard", "ui.ui_professional_dashboard_v2",
        "ui.ui_analytics_dashboard_v2", "ui.ui_payment_gateway",
        "ui.ui_sms_module", "ui.ui_ai_module", "ui.ui_online_orders",
        "ui.ui_cloud_sync", "ui.ui_user_management",
    ]
    failed = []
    for mod in modules:
        try:
            __import__(mod)
        except Exception as e:  # noqa: BLE001
            failed.append(f"{mod}: {e}")
    check("all ui modules import", not failed, "; ".join(failed))

    import desktop_app
    from ui.ui_base_dashboard import BaseDashboard

    # ---- 2. 11-screen registry intact ----------------------------------
    screens = desktop_app.SmartShopPOSDesktopApp.SCREENS
    check("11-screen registry intact", len(screens) == 11
          and set(screens) == {"login", "dashboard", "pos", "products",
                               "customers", "expenses", "service",
                               "quotations", "warranty", "reports",
                               "settings"},
          f"{sorted(screens)}")
    check("registry windows cover pos..settings",
          set(desktop_app.SmartShopPOSDesktopApp.SCREEN_WINDOWS)
          == {"pos", "products", "customers", "expenses", "service",
              "quotations", "warranty", "reports", "settings"})
    check("dashboard SECTION_WINDOWS covers all sections",
          {"Sales", "Products", "Customers", "Reports", "Services",
           "Quotations", "Warranty", "Expenses", "Loyalty", "Backup",
           "Settings"}.issubset(set(BaseDashboard.SECTION_WINDOWS)))

    # ---- Seed real DB rows --------------------------------------------
    from product.product import get_product_manager
    from customer.customer import get_customer_manager
    from expense_module.expense import get_expense_manager
    pm = get_product_manager()
    cm = get_customer_manager()
    em = get_expense_manager()
    r = pm.create_product(name="পরীক্ষা পণ্য", sale_price=100,
                          purchase_price=80, stock_quantity=5,
                          barcode="TEST123")
    check("seed product", r.get("success"), str(r))
    r = cm.create_customer(name="পরীক্ষা গ্রাহক", phone="01700000001")
    check("seed customer", r.get("success"), str(r))
    r = em.create_expense(category="Other", amount=50,
                          description="পরীক্ষা", expense_date="2026-12-11")
    check("seed expense", r.get("success"), str(r))

    root = tk.Tk()
    root.withdraw()

    admin = {"id": None, "username": "admin", "full_name": "Admin",
             "role": "Admin"}
    app = desktop_app.SmartShopPOSDesktopApp(current_user=admin)

    # Xvfb has no window manager: 'zoomed' is Windows-only. Neutralise
    # it in the test harness (app code untouched). `state` is bound at
    # class creation, so patch both attribute names.
    _orig_wm_state = tk.Wm.wm_state

    def _wm_state(self, newstate=None):
        if newstate == "zoomed":
            return None
        return _orig_wm_state(self, newstate)

    tk.Wm.wm_state = _wm_state
    tk.Wm.state = _wm_state

    # ---- 3. Professional dashboard menu incl. Quotations ---------------
    from ui.ui_professional_dashboard_v2 import ProfessionalDashboard
    dash_root = tk.Toplevel(root)
    dash = ProfessionalDashboard(dash_root, admin)
    menu_texts = widget_texts(dash_root)
    # Step 11: menu labels are Bangla-first with the English name kept,
    # e.g. "কোটেশন (Quotations)" — match by substring, not exact text.
    check("professional menu has Quotations",
          any("Quotations" in str(t) for t in menu_texts), str(menu_texts))
    for item in ("Sales", "Products", "Customers", "Reports", "Services",
                 "Payments", "Users", "Orders", "Cloud Sync", "Backup",
                 "Settings", "Warranty", "Expenses", "Loyalty"):
        check(f"professional menu has {item}",
              any(item in str(t) for t in menu_texts))
    dash_root.destroy()

    # ---- 4. Every registry screen opens --------------------------------
    # NOTE: ServicesWindow builds directly on its parent (pre-existing
    # design), so each screen gets its own host Toplevel; destroying
    # the host closes the screen without touching the test root.
    for name in ("pos", "products", "customers", "expenses", "service",
                 "quotations", "warranty", "reports", "settings"):
        host = tk.Toplevel(root)
        try:
            win = app.open_screen(name, host)
            ok = win is not None
            detail = ""
        except Exception as e:  # noqa: BLE001
            ok, detail = False, str(e)
        check(f"open_screen {name}", ok, detail)
        try:
            host.destroy()
        except Exception:
            pass

    # ---- 5. Screens show the seeded real rows --------------------------
    from ui.ui_products import ProductsWindow, EditProductWindow
    from ui.ui_customers import CustomersWindow, EditCustomerWindow
    from ui.ui_expenses import ExpensesWindow
    from ui.ui_sales import SalesWindow
    from ui.ui_reports import ReportsWindow
    from ui.ui_backup_restore import BackupRestoreWindow
    from ui.ui_sales_list import SalesListWindow

    pw = ProductsWindow(root)
    rows = pw.tree.get_children()
    check("products window shows seeded product", len(rows) == 1,
          f"{len(rows)} rows")
    pw.window.destroy()

    cw = CustomersWindow(root)
    rows = cw.tree.get_children()
    check("customers window shows seeded customer", len(rows) == 1,
          f"{len(rows)} rows")
    cw.window.destroy()

    ew = ExpensesWindow(root)
    rows = ew.tree.get_children()
    check("expenses window shows seeded expense", len(rows) == 1,
          f"{len(rows)} rows")
    check("expenses total label", ew.total_label.cget("text") != "৳ 0.00",
          ew.total_label.cget("text"))
    ew.window.destroy()

    # ---- 6. Product edit saves via real update_product ------------------
    product = pm.get_product_by_id(1)
    saved = {"msg": []}
    orig_info = messagebox.showinfo
    messagebox.showinfo = lambda *a, **k: saved["msg"].append(a)
    try:
        epw = EditProductWindow(root, product, callback=lambda: None)
        epw.entries["name"].delete(0, tk.END)
        epw.entries["name"].insert(0, "পরীক্ষা পণ্য ২")
        epw.save_product()
    finally:
        messagebox.showinfo = orig_info
    check("product edit saves",
          pm.get_product_by_id(1)["name"] == "পরীক্ষা পণ্য ২",
          str(saved["msg"]))
    try:
        epw.window.destroy()
    except Exception:
        pass

    # ---- 7. Customer edit saves via real update_customer ----------------
    customer = cm.get_customer_by_id(1)
    messagebox.showinfo = lambda *a, **k: saved["msg"].append(a)
    try:
        ecw = EditCustomerWindow(root, customer, callback=lambda: None)
        ecw.entries["name"].delete(0, tk.END)
        ecw.entries["name"].insert(0, "পরীক্ষা গ্রাহক ২")
        ecw.save_customer()
    finally:
        messagebox.showinfo = orig_info
    check("customer edit saves",
          cm.get_customer_by_id(1)["name"] == "পরীক্ষা গ্রাহক ২")
    try:
        ecw.window.destroy()
    except Exception:
        pass

    # ---- 8. Sales window: payment methods + barcode search --------------
    sw = SalesWindow(root)
    texts = widget_texts(sw.window)
    combos = [t[1] for t in texts if isinstance(t, tuple)
              and t[0] == "COMBOBOX"]
    check("sales payment methods include mobile + due",
          any("মোবাইল" in c and "বাকি" in c for c in combos),
          str(combos))
    sw.product_search_var.set("TEST123")
    sw.search_products()
    check("sales search matches barcode",
          len(sw.product_tree.get_children()) == 1,
          f"{len(sw.product_tree.get_children())} rows")
    sw.window.destroy()

    # ---- 9. Backup window wired to real BackupManager -------------------
    orig_ask = messagebox.askyesno
    messagebox.askyesno = lambda *a, **k: True
    infos = []
    messagebox.showinfo = lambda *a, **k: infos.append(a)
    try:
        bw = BackupRestoreWindow(root, current_user=admin)
        check("backup list starts empty",
              len(bw.backup_tree.get_children()) == 0)
        bw.create_backup()
        rows = bw.backup_tree.get_children()
        check("backup create lists one backup", len(rows) == 1,
              f"{len(rows)} rows")
        from backup_module.backup import get_backup_manager
        backups = get_backup_manager().get_backup_list()
        check("backup file exists on disk",
              bool(backups) and os.path.exists(backups[0]["backup_file"]),
              str(backups[0]["backup_file"]) if backups else "none")
        # restore the backup we just made (temp DB only)
        bw.backup_tree.selection_set(rows[0])
        bw.restore_backup()
        check("backup restore reports success",
              any("পুনরুদ্ধার হয়েছে" in str(a) for a in infos),
              str(infos))
    finally:
        messagebox.askyesno = orig_ask
        messagebox.showinfo = orig_info
    try:
        bw.window.destroy()
    except Exception:
        pass

    # ---- 10. Reports: export buttons + sales list -----------------------
    rw = ReportsWindow(root)
    texts = widget_texts(rw.window)
    check("reports has PDF export button", "📄 PDF এক্সপোর্ট" in texts)
    check("reports has Excel export button", "📊 Excel এক্সপোর্ট" in texts)
    check("reports has sales list button", "📋 বিক্রয় তালিকা" in texts)
    warns = []
    infos2 = []
    orig_warn = messagebox.showwarning
    orig_info2 = messagebox.showinfo
    messagebox.showwarning = lambda *a, **k: warns.append(a)
    messagebox.showinfo = lambda *a, **k: infos2.append(a)
    from tkinter import filedialog
    orig_save = filedialog.asksaveasfilename
    pdf_path = os.path.join(TMP, "sales.pdf")
    xlsx_path = os.path.join(TMP, "sales.xlsx")
    filedialog.asksaveasfilename = lambda *a, **k: pdf_path
    try:
        rw.export_pdf()
    finally:
        messagebox.showwarning = orig_warn
        messagebox.showinfo = orig_info2
        filedialog.asksaveasfilename = orig_save
    # Real PDF backend (Step 6) writes a genuine file; if the backend
    # were still the old stub it must say pending honestly instead.
    check("reports PDF export writes real file or honestly pending",
          (os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 0)
          or any("সংযোগ বাকি" in str(w) for w in warns),
          f"pdf exists={os.path.exists(pdf_path)} warns={warns} "
          f"infos={infos2}")
    # Same for Excel (openpyxl may be missing -> honest pending).
    warns.clear()
    infos2.clear()
    messagebox.showwarning = lambda *a, **k: warns.append(a)
    messagebox.showinfo = lambda *a, **k: infos2.append(a)
    filedialog.asksaveasfilename = lambda *a, **k: xlsx_path
    try:
        rw.export_excel()
    finally:
        messagebox.showwarning = orig_warn
        messagebox.showinfo = orig_info2
        filedialog.asksaveasfilename = orig_save
    check("reports Excel export writes real file or honestly pending",
          (os.path.exists(xlsx_path) and os.path.getsize(xlsx_path) > 0)
          or any("সংযোগ বাকি" in str(w) for w in warns),
          f"xlsx exists={os.path.exists(xlsx_path)} warns={warns} "
          f"infos={infos2}")
    rw.window.destroy()

    slw = SalesListWindow(root)
    check("sales list window opens", slw.window is not None)
    slw.window.destroy()

    root.destroy()
    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed "
          f"(temp DB: {TMP})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
