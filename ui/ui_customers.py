"""SmartShop POS - Customers Window"""
import tkinter as tk
from tkinter import ttk, messagebox
from customer.customer import get_customer_manager

class CustomersWindow:
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("কাস্টমার তালিকা")
        self.window.geometry("1200x700")
        self.customer_manager = get_customer_manager()
        self.setup_ui()
        self.load_customers()
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=10)
        ttk.Button(btn_frame, text="নতুন কাস্টমার", command=self.add_customer).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="সম্পাদনা", command=self.edit_customer).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="রিফ্রেশ", command=self.load_customers).pack(side=tk.LEFT, padx=5)
        
        search_frame = ttk.Frame(main_frame)
        search_frame.pack(fill=tk.X, pady=5)
        ttk.Label(search_frame, text="খুঁজুন:").pack(side=tk.LEFT, padx=5)
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(search_frame, textvariable=self.search_var, width=40)
        search_entry.pack(side=tk.LEFT, padx=5)
        search_entry.bind('<KeyRelease>', self.search_customers)
        
        table_frame = ttk.Frame(main_frame)
        table_frame.pack(fill=tk.BOTH, expand=True, pady=10)
        
        columns = ('id', 'name', 'phone', 'email', 'address', 'points', 'purchase')
        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=20)
        self.tree.heading('id', text='ID')
        self.tree.heading('name', text='নাম')
        self.tree.heading('phone', text='ফোন')
        self.tree.heading('email', text='ইমেইল')
        self.tree.heading('address', text='ঠিকানা')
        self.tree.heading('points', text='পয়েন্ট')
        self.tree.heading('purchase', text='মোট ক্রয়')
        
        for col in columns:
            self.tree.column(col, width=100)
        self.tree.column('name', width=200)
        self.tree.column('address', width=250)
        
        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def load_customers(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        customers = self.customer_manager.get_all_customers()
        for c in customers:
            self.tree.insert('', 'end', values=(c['id'], c['name'], c['phone'], c['email'] or '', c['address'] or '', c['loyalty_points'], f"৳{c['total_purchase']:.2f}"))
    
    def search_customers(self, event=None):
        keyword = self.search_var.get()
        for item in self.tree.get_children():
            self.tree.delete(item)
        customers = self.customer_manager.search_customers(keyword) if keyword else self.customer_manager.get_all_customers()
        for c in customers:
            self.tree.insert('', 'end', values=(c['id'], c['name'], c['phone'], c['email'] or '', c['address'] or '', c['loyalty_points'], f"৳{c['total_purchase']:.2f}"))
    
    def add_customer(self):
        AddCustomerWindow(self.window, callback=self.load_customers)

    def edit_customer(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "কাস্টমার সিলেক্ট করুন")
            return
        customer_id = self.tree.item(selection[0])['values'][0]
        customer = self.customer_manager.get_customer_by_id(int(customer_id))
        if not customer:
            messagebox.showerror("ত্রুটি", "কাস্টমার পাওয়া যায়নি")
            return
        EditCustomerWindow(self.window, customer, callback=self.load_customers)


class EditCustomerWindow:
    """বিদ্যমান কাস্টমার সম্পাদনা — আসল update_customer দিয়ে সংরক্ষণ।"""

    def __init__(self, parent, customer, callback=None):
        self.window = tk.Toplevel(parent)
        self.window.title("কাস্টমার সম্পাদনা")
        self.window.geometry("500x400")
        self.customer_manager = get_customer_manager()
        self.customer = customer
        self.callback = callback
        self.setup_ui()

    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)

        fields = [
            ("নাম:*", "name"),
            ("ফোন:*", "phone"),
            ("ইমেইল:", "email"),
            ("ঠিকানা:", "address"),
        ]

        current = {
            "name": self.customer.get('name') or '',
            "phone": self.customer.get('phone') or '',
            "email": self.customer.get('email') or '',
            "address": self.customer.get('address') or '',
        }

        self.entries = {}
        for i, (label, key) in enumerate(fields):
            ttk.Label(main_frame, text=label).grid(row=i, column=0, sticky=tk.W, pady=5, padx=5)
            entry = ttk.Entry(main_frame, width=40)
            entry.grid(row=i, column=1, pady=5, padx=5)
            entry.insert(0, current[key])
            self.entries[key] = entry

        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=len(fields), column=0, columnspan=2, pady=20)
        ttk.Button(btn_frame, text="সংরক্ষণ", command=self.save_customer).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বাতিল", command=self.window.destroy).pack(side=tk.LEFT, padx=5)

    def save_customer(self):
        name = self.entries['name'].get()
        phone = self.entries['phone'].get()

        if not name or not phone:
            messagebox.showerror("এরর", "নাম এবং ফোন প্রয়োজন")
            return

        try:
            result = self.customer_manager.update_customer(
                int(self.customer['id']),
                name=name,
                phone=phone,
                email=self.entries['email'].get() or None,
                address=self.entries['address'].get() or None
            )

            if result['success']:
                messagebox.showinfo("সফল", "কাস্টমার হালনাগাদ হয়েছে")
                if self.callback:
                    self.callback()
                self.window.destroy()
            else:
                messagebox.showerror("ব্যর্থ", result['message'])
        except Exception as e:
            messagebox.showerror("এরর", str(e))

class AddCustomerWindow:
    def __init__(self, parent, callback=None):
        self.window = tk.Toplevel(parent)
        self.window.title("নতুন কাস্টমার")
        self.window.geometry("500x400")
        self.customer_manager = get_customer_manager()
        self.callback = callback
        self.setup_ui()
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        fields = [
            ("নাম:*", "name"),
            ("ফোন:*", "phone"),
            ("ইমেইল:", "email"),
            ("ঠিকানা:", "address"),
        ]
        
        self.entries = {}
        for i, (label, key) in enumerate(fields):
            ttk.Label(main_frame, text=label).grid(row=i, column=0, sticky=tk.W, pady=5, padx=5)
            entry = ttk.Entry(main_frame, width=40)
            entry.grid(row=i, column=1, pady=5, padx=5)
            self.entries[key] = entry
        
        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=len(fields), column=0, columnspan=2, pady=20)
        ttk.Button(btn_frame, text="সংরক্ষণ", command=self.save_customer).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বাতিল", command=self.window.destroy).pack(side=tk.LEFT, padx=5)
    
    def save_customer(self):
        name = self.entries['name'].get()
        phone = self.entries['phone'].get()
        
        if not name or not phone:
            messagebox.showerror("এরর", "নাম এবং ফোন প্রয়োজন")
            return
        
        try:
            result = self.customer_manager.create_customer(
                name=name,
                phone=phone,
                email=self.entries['email'].get() or None,
                address=self.entries['address'].get() or None
            )
            
            if result['success']:
                messagebox.showinfo("সফল", "কাস্টমার যুক্ত হয়েছে")
                if self.callback:
                    self.callback()
                self.window.destroy()
            else:
                messagebox.showerror("ব্যর্থ", result['message'])
        except Exception as e:
            messagebox.showerror("এরর", str(e))
