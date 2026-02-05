"""SmartShop POS - Expenses Window"""
import tkinter as tk
from tkinter import ttk, messagebox
from expense_module.expense import get_expense_manager
from datetime import datetime

class ExpensesWindow:
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("খরচ ম্যানেজমেন্ট")
        self.window.geometry("1200x700")
        self.expense_manager = get_expense_manager()
        self.setup_ui()
        self.load_expenses()
    
    def setup_ui(self):
        tk.Label(self.window, text="💸 খরচ ম্যানেজমেন্ট", font=('Arial', 18, 'bold'), fg='#2563eb').pack(pady=10)
        
        btn_frame = ttk.Frame(self.window)
        btn_frame.pack(fill=tk.X, padx=20, pady=10)
        ttk.Button(btn_frame, text="নতুন খরচ যোগ করুন", command=self.add_expense).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="রিফ্রেশ", command=self.load_expenses).pack(side=tk.LEFT, padx=5)
        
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
        except:
            pass
    
    def add_expense(self):
        AddExpenseWindow(self.window, callback=self.load_expenses)

class AddExpenseWindow:
    def __init__(self, parent, callback=None):
        self.window = tk.Toplevel(parent)
        self.window.title("নতুন খরচ")
        self.window.geometry("500x400")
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
        
        ttk.Label(main_frame, text="বিবরণ:", font=('Arial', 11)).grid(row=2, column=0, sticky=tk.W, pady=10)
        self.description = tk.Text(main_frame, width=30, height=5)
        self.description.grid(row=2, column=1, pady=10)
        
        ttk.Label(main_frame, text="তারিখ:", font=('Arial', 11)).grid(row=3, column=0, sticky=tk.W, pady=10)
        self.date = ttk.Entry(main_frame, width=40)
        self.date.insert(0, datetime.now().strftime('%Y-%m-%d'))
        self.date.grid(row=3, column=1, pady=10)
        
        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=4, column=0, columnspan=2, pady=20)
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
                expense_date=self.date.get()
            )
            
            if result['success']:
                messagebox.showinfo("সফল", "খরচ যুক্ত হয়েছে")
                if self.callback:
                    self.callback()
                self.window.destroy()
            else:
                messagebox.showerror("ব্যর্থ", result['message'])
        except Exception as e:
            messagebox.showerror("ত্রুটি", str(e))
