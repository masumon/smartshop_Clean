"""SmartShop POS - Warranties Window"""
import tkinter as tk
from tkinter import ttk, messagebox
from warranty_module.warranty import get_warranty_manager

class WarrantiesWindow:
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("ওয়ারেন্টি ম্যানেজমেন্ট")
        self.window.geometry("1200x700")
        self.warranty_manager = get_warranty_manager()
        self.setup_ui()
        self.load_warranties()
    
    def setup_ui(self):
        tk.Label(self.window, text="🛡️ ওয়ারেন্টি ম্যানেজমেন্ট", font=('Arial', 18, 'bold'), fg='#2563eb').pack(pady=10)
        
        btn_frame = ttk.Frame(self.window)
        btn_frame.pack(fill=tk.X, padx=20, pady=10)
        ttk.Button(btn_frame, text="নতুন ওয়ারেন্টি", command=self.add_warranty).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="ক্লেইম করুন", command=self.claim_warranty).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="রিফ্রেশ", command=self.load_warranties).pack(side=tk.LEFT, padx=5)
        
        table_frame = ttk.Frame(self.window)
        table_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        
        columns = ('id', 'product', 'customer', 'start_date', 'end_date', 'status')
        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=20)
        self.tree.heading('id', text='ID')
        self.tree.heading('product', text='পণ্য')
        self.tree.heading('customer', text='কাস্টমার')
        self.tree.heading('start_date', text='শুরু')
        self.tree.heading('end_date', text='শেষ')
        self.tree.heading('status', text='স্ট্যাটাস')
        
        for col in columns:
            self.tree.column(col, width=150)
        
        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def load_warranties(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        try:
            warranties = self.warranty_manager.get_all_warranties()
            for w in warranties:
                status = "সক্রিয়" if w['is_active'] else "মেয়াদোত্তীর্ণ"
                self.tree.insert('', 'end', values=(w['id'], w.get('product_name', 'N/A'), w.get('customer_name', 'N/A'), w['start_date'], w['end_date'], status))
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"ওয়ারেন্টি লোড করতে ব্যর্থ: {str(e)}")
    
    def add_warranty(self):
        AddWarrantyWindow(self.window, callback=self.load_warranties)

    def claim_warranty(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "একটি ওয়ারেন্টি সিলেক্ট করুন")
            return
        warranty_id = self.tree.item(selection[0])['values'][0]
        ClaimWarrantyWindow(self.window, warranty_id, callback=self.load_warranties)


class AddWarrantyWindow:
    """নতুন ওয়ারেন্টি যোগ"""
    def __init__(self, parent, callback=None):
        self.window = tk.Toplevel(parent)
        self.window.title("নতুন ওয়ারেন্টি")
        self.window.geometry("500x450")
        self.window.transient(parent)
        self.window.grab_set()
        self.callback = callback
        self.warranty_manager = get_warranty_manager()
        self.setup_ui()

    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="নতুন ওয়ারেন্টি", font=('Arial', 16, 'bold')).pack(pady=(0, 20))

        fields = [
            ("ইনভয়েস নম্বর:", "invoice_no"),
            ("পণ্যের নাম:", "product_name"),
            ("কাস্টমারের নাম:", "customer_name"),
            ("কাস্টমারের ফোন:", "customer_phone"),
            ("ওয়ারেন্টি সময়কাল (দিন):", "warranty_days"),
            ("বিবরণ:", "description"),
        ]

        self.entries = {}
        for label, key in fields:
            ttk.Label(main_frame, text=label).pack(anchor=tk.W, pady=(5, 2))
            entry = ttk.Entry(main_frame, width=50)
            entry.pack(pady=(0, 5))
            self.entries[key] = entry

        self.entries['warranty_days'].insert(0, '365')

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(pady=20)
        ttk.Button(btn_frame, text="সংরক্ষণ", command=self.save).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বাতিল", command=self.window.destroy).pack(side=tk.LEFT, padx=5)

    def save(self):
        product_name = self.entries['product_name'].get()
        customer_name = self.entries['customer_name'].get()

        if not product_name or not customer_name:
            messagebox.showerror("ত্রুটি", "পণ্য এবং কাস্টমারের নাম প্রয়োজন")
            return

        try:
            from db import get_db
            from utils import get_current_date, add_days
            db = get_db()
            start_date = get_current_date()
            days = int(self.entries['warranty_days'].get() or 365)
            end_date = add_days(start_date, days)

            db.execute("""
                INSERT INTO warranties (invoice_no, product_name, customer_name, customer_phone,
                    start_date, end_date, warranty_days, description, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
            """, (
                self.entries['invoice_no'].get(),
                product_name,
                customer_name,
                self.entries['customer_phone'].get(),
                start_date,
                end_date,
                days,
                self.entries['description'].get()
            ))
            messagebox.showinfo("সফল", "ওয়ারেন্টি যুক্ত হয়েছে")
            if self.callback:
                self.callback()
            self.window.destroy()
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"এরর: {str(e)}")


class ClaimWarrantyWindow:
    """ওয়ারেন্টি ক্লেইম"""
    def __init__(self, parent, warranty_id, callback=None):
        self.window = tk.Toplevel(parent)
        self.window.title("ওয়ারেন্টি ক্লেইম")
        self.window.geometry("500x350")
        self.window.transient(parent)
        self.window.grab_set()
        self.warranty_id = warranty_id
        self.callback = callback
        self.setup_ui()

    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text=f"ওয়ারেন্টি ক্লেইম #{self.warranty_id}", font=('Arial', 16, 'bold')).pack(pady=(0, 20))

        ttk.Label(main_frame, text="সমস্যার বিবরণ:").pack(anchor=tk.W, pady=(5, 2))
        self.issue_text = tk.Text(main_frame, height=5, width=50)
        self.issue_text.pack(pady=(0, 10))

        ttk.Label(main_frame, text="সিদ্ধান্ত:").pack(anchor=tk.W, pady=(5, 2))
        self.resolution = ttk.Combobox(main_frame, values=["মেরামত", "প্রতিস্থাপন", "ফেরত"], width=48)
        self.resolution.set("মেরামত")
        self.resolution.pack(pady=(0, 10))

        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(pady=20)
        ttk.Button(btn_frame, text="ক্লেইম জমা দিন", command=self.submit).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বাতিল", command=self.window.destroy).pack(side=tk.LEFT, padx=5)

    def submit(self):
        issue = self.issue_text.get("1.0", tk.END).strip()
        if not issue:
            messagebox.showerror("ত্রুটি", "সমস্যার বিবরণ লিখুন")
            return

        try:
            from db import get_db
            from utils import get_current_date
            db = get_db()
            db.execute("""
                INSERT INTO warranty_claims (warranty_id, issue_description, resolution, claim_date, status)
                VALUES (?, ?, ?, ?, 'pending')
            """, (self.warranty_id, issue, self.resolution.get(), get_current_date()))

            messagebox.showinfo("সফল", "ওয়ারেন্টি ক্লেইম জমা হয়েছে")
            if self.callback:
                self.callback()
            self.window.destroy()
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"এরর: {str(e)}")
