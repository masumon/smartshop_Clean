"""SmartShop POS - Products Window"""
import tkinter as tk
from tkinter import ttk, messagebox
from product.product import get_product_manager

class ProductsWindow:
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("পণ্য তালিকা")
        self.window.geometry("1200x700")
        self.product_manager = get_product_manager()
        self.setup_ui()
        self.load_products()
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=10)
        ttk.Button(btn_frame, text="নতুন পণ্য", command=self.add_product).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="সম্পাদনা", command=self.edit_product).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="রিফ্রেশ", command=self.load_products).pack(side=tk.LEFT, padx=5)
        
        search_frame = ttk.Frame(main_frame)
        search_frame.pack(fill=tk.X, pady=5)
        ttk.Label(search_frame, text="খুঁজুন:").pack(side=tk.LEFT, padx=5)
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(search_frame, textvariable=self.search_var, width=40)
        search_entry.pack(side=tk.LEFT, padx=5)
        search_entry.bind('<KeyRelease>', self.search_products)
        
        table_frame = ttk.Frame(main_frame)
        table_frame.pack(fill=tk.BOTH, expand=True, pady=10)
        
        columns = ('id', 'barcode', 'name', 'category', 'brand', 'price', 'stock')
        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=20)
        self.tree.heading('id', text='ID')
        self.tree.heading('barcode', text='বারকোড')
        self.tree.heading('name', text='পণ্য')
        self.tree.heading('category', text='ক্যাটাগরি')
        self.tree.heading('brand', text='ব্র্যান্ড')
        self.tree.heading('price', text='মূল্য')
        self.tree.heading('stock', text='স্টক')
        
        for col in columns:
            self.tree.column(col, width=100)
        self.tree.column('name', width=250)
        
        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def load_products(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        products = self.product_manager.get_all_products()
        for p in products:
            self.tree.insert('', 'end', values=(p['id'], p['barcode'] or '', p['name'], p['category'] or '', p['brand'] or '', p['sale_price'], p['stock_quantity']))
    
    def search_products(self, event=None):
        keyword = self.search_var.get()
        for item in self.tree.get_children():
            self.tree.delete(item)
        products = self.product_manager.search_products(keyword) if keyword else self.product_manager.get_all_products()
        for p in products:
            self.tree.insert('', 'end', values=(p['id'], p['barcode'] or '', p['name'], p['category'] or '', p['brand'] or '', p['sale_price'], p['stock_quantity']))
    
    def add_product(self):
        AddProductWindow(self.window, callback=self.load_products)
    
    def edit_product(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "পণ্য সিলেক্ট করুন")
            return
        product_id = self.tree.item(selection[0])['values'][0]
        product = self.product_manager.get_product_by_id(int(product_id))
        if not product:
            messagebox.showerror("ত্রুটি", "পণ্য পাওয়া যায়নি")
            return
        EditProductWindow(self.window, product, callback=self.load_products)


class EditProductWindow:
    """বিদ্যমান পণ্য সম্পাদনা — আসল update_product দিয়ে সংরক্ষণ।"""

    def __init__(self, parent, product, callback=None):
        self.window = tk.Toplevel(parent)
        self.window.title("পণ্য সম্পাদনা")
        self.window.geometry("600x500")
        self.product_manager = get_product_manager()
        self.product = product
        self.callback = callback
        self.setup_ui()

    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)

        fields = [
            ("বারকোড:", "barcode"),
            ("পণ্যের নাম:*", "name"),
            ("ক্যাটাগরি:", "category"),
            ("ব্র্যান্ড:", "brand"),
            ("একক:", "unit"),
            ("ক্রয়মূল্য:", "purchase"),
            ("বিক্রয়মূল্য:*", "sale"),
            ("স্টক:", "stock"),
        ]

        current = {
            "barcode": self.product.get('barcode') or '',
            "name": self.product.get('name') or '',
            "category": self.product.get('category') or '',
            "brand": self.product.get('brand') or '',
            "unit": self.product.get('unit') or 'pcs',
            "purchase": str(self.product.get('purchase_price') or 0),
            "sale": str(self.product.get('sale_price') or ''),
            "stock": str(self.product.get('stock_quantity') or 0),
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
        ttk.Button(btn_frame, text="সংরক্ষণ", command=self.save_product).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বাতিল", command=self.window.destroy).pack(side=tk.LEFT, padx=5)

    def save_product(self):
        name = self.entries['name'].get()
        sale_price = self.entries['sale'].get()

        if not name or not sale_price:
            messagebox.showerror("এরর", "নাম এবং মূল্য প্রয়োজন")
            return

        try:
            result = self.product_manager.update_product(
                int(self.product['id']),
                barcode=self.entries['barcode'].get() or None,
                name=name,
                category=self.entries['category'].get() or None,
                brand=self.entries['brand'].get() or None,
                unit=self.entries['unit'].get() or 'pcs',
                purchase_price=float(self.entries['purchase'].get() or 0),
                sale_price=float(sale_price),
                stock_quantity=int(self.entries['stock'].get() or 0)
            )

            if result['success']:
                messagebox.showinfo("সফল", "পণ্য হালনাগাদ হয়েছে")
                if self.callback:
                    self.callback()
                self.window.destroy()
            else:
                messagebox.showerror("ব্যর্থ", result['message'])
        except Exception as e:
            messagebox.showerror("এরর", str(e))

class AddProductWindow:
    def __init__(self, parent, callback=None):
        self.window = tk.Toplevel(parent)
        self.window.title("নতুন পণ্য")
        self.window.geometry("600x500")
        self.product_manager = get_product_manager()
        self.callback = callback
        self.setup_ui()
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        fields = [
            ("বারকোড:", "barcode"),
            ("পণ্যের নাম:*", "name"),
            ("ক্যাটাগরি:", "category"),
            ("ব্র্যান্ড:", "brand"),
            ("একক:", "unit"),
            ("ক্রয়মূল্য:", "purchase"),
            ("বিক্রয়মূল্য:*", "sale"),
            ("স্টক:", "stock"),
        ]
        
        self.entries = {}
        for i, (label, key) in enumerate(fields):
            ttk.Label(main_frame, text=label).grid(row=i, column=0, sticky=tk.W, pady=5, padx=5)
            entry = ttk.Entry(main_frame, width=40)
            entry.grid(row=i, column=1, pady=5, padx=5)
            self.entries[key] = entry
        
        self.entries['unit'].insert(0, 'pcs')
        self.entries['stock'].insert(0, '0')
        
        btn_frame = ttk.Frame(main_frame)
        btn_frame.grid(row=len(fields), column=0, columnspan=2, pady=20)
        ttk.Button(btn_frame, text="সংরক্ষণ", command=self.save_product).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বাতিল", command=self.window.destroy).pack(side=tk.LEFT, padx=5)
    
    def save_product(self):
        name = self.entries['name'].get()
        sale_price = self.entries['sale'].get()
        
        if not name or not sale_price:
            messagebox.showerror("এরর", "নাম এবং মূল্য প্রয়োজন")
            return
        
        try:
            result = self.product_manager.create_product(
                barcode=self.entries['barcode'].get() or None,
                name=name,
                category=self.entries['category'].get() or None,
                brand=self.entries['brand'].get() or None,
                unit=self.entries['unit'].get() or 'pcs',
                purchase_price=float(self.entries['purchase'].get() or 0),
                sale_price=float(sale_price),
                stock_quantity=int(self.entries['stock'].get() or 0)
            )
            
            if result['success']:
                messagebox.showinfo("সফল", "পণ্য যুক্ত হয়েছে")
                if self.callback:
                    self.callback()
                self.window.destroy()
            else:
                messagebox.showerror("ব্যর্থ", result['message'])
        except Exception as e:
            messagebox.showerror("এরর", str(e))
