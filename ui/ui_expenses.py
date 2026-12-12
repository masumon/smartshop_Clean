"""SmartShop POS - Expenses Window"""
import tkinter as tk
from tkinter import ttk, messagebox
from expense_module.expense import get_expense_manager
from datetime import date, datetime


def close_day_end(db, day, counted_cash, user_id):
    """Headless-testable day-end close (Step 8 wiring).

    Calls the real ``DayEndManager.close_day_end`` and returns its
    result dict unchanged (``{'success': bool, 'message': ...}``).
    ``db`` may be None (uses the default DB) or a DatabaseManager;
    ``day`` is a ``YYYY-MM-DD`` string (None/'' means today).
    The Tk dialog below is only a thin wrapper around this function,
    so the close behaviour is testable without opening a window.
    """
    from expense_module.day_end import DayEndManager
    return DayEndManager(db=db).close_day_end(day, counted_cash, user_id)


def get_day_end_status(db, day=None):
    """Today's (or ``day``'s) closing status: 'closed' / 'reopened' /
    'open'. Returns 'open' when there is no closing row or the DB is
    unavailable — never raises."""
    try:
        from expense_module.day_end import DayEndManager
        closing = DayEndManager(db=db).get_closing(day)
        return (closing or {}).get('status') or 'open'
    except Exception:
        return 'open'


class ExpensesWindow:
    def __init__(self, parent, user_id=None, db=None,
                 expense_manager=None):
        self.window = tk.Toplevel(parent)
        self.window.title("খরচ ম্যানেজমেন্ট")
        self.window.geometry("1200x700")
        self.user_id = user_id
        self._db = db
        # Injectable for tests; None means the shared manager (which
        # binds the app default DB at first use).
        self.expense_manager = (expense_manager if expense_manager
                                is not None else get_expense_manager())
        self.setup_ui()
        self.load_expenses()

    def setup_ui(self):
        tk.Label(self.window, text="💸 খরচ ম্যানেজমেন্ট", font=('Arial', 18, 'bold'), fg='#2563eb').pack(pady=10)

        btn_frame = ttk.Frame(self.window)
        btn_frame.pack(fill=tk.X, padx=20, pady=10)
        ttk.Button(btn_frame, text="নতুন খরচ যোগ করুন", command=self.add_expense).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="মুছুন", command=self.delete_expense).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="রিফ্রেশ", command=self.load_expenses).pack(side=tk.LEFT, padx=5)
        # Step 8: day-end close button, wired to the real close function
        # (was missing entirely — no way to close the day from this
        # screen). Opens a dialog asking for the counted cash.
        ttk.Button(btn_frame, text="📒 দিনের হিসাব বন্ধ",
                   command=self.open_day_end_close).pack(side=tk.LEFT, padx=5)
        
        table_frame = ttk.Frame(self.window)
        table_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        
        columns = ('id', 'category', 'amount', 'description', 'date')
        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=20)
        self.tree.heading('id', text='ID')
        self.tree.heading('category', text='ক্যাটাগরি')
        self.tree.heading('amount', text='পরিমাণ')
        self.tree.heading('description', text='বিবরণ')
        self.tree.heading('date', text='তারিখ')
        
        for col in columns:
            self.tree.column(col, width=150)
        self.tree.column('description', width=400)
        
        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Summary
        summary_frame = ttk.Frame(self.window)
        summary_frame.pack(fill=tk.X, padx=20, pady=10)
        ttk.Label(summary_frame, text="মোট খরচ:", font=('Arial', 12, 'bold')).pack(side=tk.LEFT, padx=10)
        self.total_label = ttk.Label(summary_frame, text="৳ 0.00", font=('Arial', 14, 'bold'), foreground='red')
        self.total_label.pack(side=tk.LEFT)
        # Day-end status (today): 'open' until the day is really closed.
        ttk.Label(summary_frame, text="দিনের হিসাব:", font=('Arial', 12, 'bold')).pack(side=tk.LEFT, padx=(30, 5))
        self.day_end_status_label = ttk.Label(summary_frame, text="—", font=('Arial', 12))
        self.day_end_status_label.pack(side=tk.LEFT)
        self.refresh_day_end_status()

    def refresh_day_end_status(self):
        """Show today's real closing status; never raises."""
        try:
            status = get_day_end_status(self._db, date.today().isoformat())
            label = {'open': 'খোলা', 'closed': 'বন্ধ হয়েছে',
                     'reopened': 'আবার খোলা'}.get(status, status)
            self.day_end_status_label.config(text=label)
        except Exception:
            pass

    def open_day_end_close(self):
        """Open the day-end close dialog (real close, not a stub)."""
        DayEndCloseWindow(self.window, db=self._db, user_id=self.user_id,
                          on_closed=self.refresh_day_end_status)
    
    def load_expenses(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        try:
            expenses = self.expense_manager.get_all_expenses()
            total = 0
            for e in expenses:
                self.tree.insert('', 'end', values=(e['id'], e['category'], f"৳ {e['amount']:,.2f}", e['description'] or '', e['expense_date']))
                total += float(e['amount'])
            self.total_label.config(text=f"৳ {total:,.2f}")
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"খরচ লোড করতে ব্যর্থ: {str(e)}")
    
    def add_expense(self):
        AddExpenseWindow(self.window, callback=self.load_expenses,
                         user_id=self.user_id)

    def delete_expense(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo("তথ্য", "মোছার জন্য একটি খরচ নির্বাচন করুন")
            return
        expense_id = self.tree.item(selected[0])['values'][0]
        if not messagebox.askyesno("নিশ্চিত করুন",
                                   "এই খরচটি মুছে ফেলবেন?"):
            return
        result = self.expense_manager.delete_expense(
            expense_id, user_id=self.user_id)
        if result.get('success'):
            messagebox.showinfo("সফল", result.get('message', 'খরচ মোছা হয়েছে'))
            self.load_expenses()
        else:
            messagebox.showerror("ব্যর্থ",
                                 result.get('message', 'খরচ মোছা যায়নি'))


class DayEndCloseWindow:
    """Day-end close dialog: asks for the counted cash, then calls the
    real close function and reports its result (success or the exact
    reason it was refused, e.g. already closed / no permission)."""

    def __init__(self, parent, db=None, user_id=None, on_closed=None):
        self.window = tk.Toplevel(parent)
        self.window.title("দিনের হিসাব বন্ধ")
        self.window.geometry("420x320")
        self._db = db
        self.user_id = user_id
        self.on_closed = on_closed
        self.setup_ui()

    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="📒 দিনের হিসাব বন্ধ",
                  font=('Arial', 14, 'bold')).pack(pady=(0, 15))

        ttk.Label(main_frame, text="তারিখ (YYYY-MM-DD):",
                  font=('Arial', 11)).pack(anchor=tk.W)
        self.date_var = tk.StringVar(value=date.today().isoformat())
        ttk.Entry(main_frame, textvariable=self.date_var,
                  width=40).pack(fill=tk.X, pady=5)

        ttk.Label(main_frame, text="গোনা টাকা (ক্যাশ ড্রয়ারে যা আছে):",
                  font=('Arial', 11)).pack(anchor=tk.W, pady=(10, 0))
        self.counted_var = tk.StringVar(value="0")
        ttk.Entry(main_frame, textvariable=self.counted_var,
                  width=40).pack(fill=tk.X, pady=5)

        self.result_label = ttk.Label(main_frame, text="", font=('Arial', 11),
                                      wraplength=360)
        self.result_label.pack(pady=10)

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=10)
        ttk.Button(btn_frame, text="দিনের হিসাব বন্ধ করুন",
                   command=self.do_close).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বাতিল",
                   command=self.window.destroy).pack(side=tk.LEFT, padx=5)

    def do_close(self):
        """Run the real close and report the result in the dialog."""
        result = close_day_end(self._db, self.date_var.get(),
                               self.counted_var.get(), self.user_id)
        message = result.get('message', '')
        self.result_label.config(text=message)
        if result.get('success'):
            messagebox.showinfo("সফল", message)
            if callable(self.on_closed):
                try:
                    self.on_closed()
                except Exception:
                    pass
            self.window.destroy()
        else:
            messagebox.showerror("ব্যর্থ", message)
        return result


class AddExpenseWindow:
    def __init__(self, parent, callback=None, user_id=None):
        self.window = tk.Toplevel(parent)
        self.window.title("নতুন খরচ")
        self.window.geometry("500x450")
        self.user_id = user_id
        self.expense_manager = get_expense_manager()
        self.callback = callback
        self.setup_ui()
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        ttk.Label(main_frame, text="ক্যাটাগরি:", font=('Arial', 11)).grid(row=0, column=0, sticky=tk.W, pady=10)
        self.category = ttk.Combobox(main_frame, values=['Rent', 'Utilities', 'Salary', 'Marketing', 'Supplies', 'Other'], width=37)
        self.category.set('Other')
        self.category.grid(row=0, column=1, pady=10)
        
        ttk.Label(main_frame, text="পরিমাণ:", font=('Arial', 11)).grid(row=1, column=0, sticky=tk.W, pady=10)
        self.amount = ttk.Entry(main_frame, width=40)
        self.amount.grid(row=1, column=1, pady=10)
        
        ttk.Label(main_frame, text="পেমেন্ট মাধ্যম:", font=('Arial', 11)).grid(row=2, column=0, sticky=tk.W, pady=10)
        self.payment_method = ttk.Combobox(
            main_frame, values=['cash', 'card', 'mobile_banking'],
            width=37, state='readonly')
        self.payment_method.set('cash')
        self.payment_method.grid(row=2, column=1, pady=10)

        ttk.Label(main_frame, text="বিবরণ:", font=('Arial', 11)).grid(row=3, column=0, sticky=tk.W, pady=10)
        self.description = tk.Text(main_frame, width=30, height=5)
        self.description.grid(row=3, column=1, pady=10)
        
        ttk.Label(main_frame, text="তারিখ:", font=('Arial', 11)).grid(row=4, column=0, sticky=tk.W, pady=10)
        self.date = ttk.Entry(main_frame, width=40)
        self.date.insert(0, datetime.now().strftime('%Y-%m-%d'))
        self.date.grid(row=4, column=1, pady=10)
        
        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=5, column=0, columnspan=2, pady=20)
        ttk.Button(btn_frame, text="সংরক্ষণ", command=self.save_expense).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বাতিল", command=self.window.destroy).pack(side=tk.LEFT, padx=5)
    
    def save_expense(self):
        amount = self.amount.get()
        if not amount:
            messagebox.showerror("ত্রুটি", "পরিমাণ লিখুন")
            return
        
        try:
            result = self.expense_manager.create_expense(
                category=self.category.get(),
                amount=float(amount),
                description=self.description.get('1.0', 'end-1c'),
                expense_date=self.date.get(),
                payment_method=self.payment_method.get(),
                user_id=self.user_id,
            )

            if result['success']:
                messagebox.showinfo("সফল", result.get('message', 'খরচ যুক্ত হয়েছে'))
                if self.callback:
                    self.callback()
                self.window.destroy()
            else:
                messagebox.showerror("ব্যর্থ", result.get('message', 'খরচ যোগ করা যায়নি'))
        except Exception as e:
            messagebox.showerror("ত্রুটি", str(e))
