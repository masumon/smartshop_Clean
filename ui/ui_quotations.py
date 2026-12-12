"""SmartShop POS - Quotations Window"""
import tkinter as tk
from tkinter import ttk, messagebox
from quotation_module.quotation import get_quotation_manager

class QuotationsWindow:
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("কোটেশন")
        self.window.geometry("1200x700")
        self.quotation_manager = get_quotation_manager()
        self.setup_ui()
        self.load_quotations()
    
    def setup_ui(self):
        tk.Label(self.window, text="📄 কোটেশন ম্যানেজমেন্ট", font=('Arial', 18, 'bold'), fg='#2563eb').pack(pady=10)
        
        btn_frame = ttk.Frame(self.window)
        btn_frame.pack(fill=tk.X, padx=20, pady=10)
        ttk.Button(btn_frame, text="নতুন কোটেশন", command=self.add_quotation).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বিক্রয়ে রূপান্তর", command=self.convert_to_sale).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="রিফ্রেশ", command=self.load_quotations).pack(side=tk.LEFT, padx=5)
        
        table_frame = ttk.Frame(self.window)
        table_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        
        columns = ('id', 'customer', 'total', 'valid_until', 'status', 'date')
        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=20)
        self.tree.heading('id', text='ID')
        self.tree.heading('customer', text='কাস্টমার')
        self.tree.heading('total', text='মোট')
        self.tree.heading('valid_until', text='বৈধতা')
        self.tree.heading('status', text='স্ট্যাটাস')
        self.tree.heading('date', text='তারিখ')
        
        for col in columns:
            self.tree.column(col, width=150)
        
        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def load_quotations(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        try:
            quotations = self.quotation_manager.get_all_quotations()
            for q in quotations:
                self.tree.insert('', 'end', values=(q['id'], q.get('customer_name', 'N/A'), f"৳ {q['total_amount']:,.2f}", q['valid_until'], q['status'], q['created_at'][:10]))
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"কোটেশন লোড করতে ব্যর্থ: {str(e)}")
    
    def add_quotation(self):
        AddQuotationWindow(self.window, callback=self.load_quotations)

    def convert_to_sale(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "একটি কোটেশন সিলেক্ট করুন")
            return
        quotation_id = self.tree.item(selection[0])['values'][0]
        if messagebox.askyesno("রূপান্তর", "এই কোটেশনটি বিক্রয়ে রূপান্তর করতে চান?"):
            try:
                result = self.quotation_manager.convert_to_sale(quotation_id)
                if result.get('success'):
                    messagebox.showinfo("সফল", f"বিক্রয়ে রূপান্তর হয়েছে\nইনভয়েস: {result.get('invoice_no', '')}")
                    self.load_quotations()
                else:
                    messagebox.showerror("ব্যর্থ", result.get('message', 'রূপান্তর ব্যর্থ'))
            except Exception as e:
                messagebox.showerror("ত্রুটি", f"এরর: {str(e)}")


class AddQuotationWindow:
    """নতুন কোটেশন তৈরি"""
    def __init__(self, parent, callback=None):
        self.window = tk.Toplevel(parent)
        self.window.title("নতুন কোটেশন")
        self.window.geometry("700x600")
        self.window.transient(parent)
        self.window.grab_set()
        self.callback = callback
        self.quotation_manager = get_quotation_manager()
        self.items = []
        self.setup_ui()

    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=15)
        main_frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(main_frame, text="নতুন কোটেশন", font=('Arial', 16, 'bold')).pack(pady=(0, 15))

        # Customer info
        cust_frame = ttk.LabelFrame(main_frame, text="কাস্টমার তথ্য", padding=10)
        cust_frame.pack(fill=tk.X, pady=(0, 10))

        ttk.Label(cust_frame, text="কাস্টমারের নাম:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.customer_name = ttk.Entry(cust_frame, width=40)
        self.customer_name.grid(row=0, column=1, pady=5, padx=5)

        ttk.Label(cust_frame, text="ফোন:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.customer_phone = ttk.Entry(cust_frame, width=40)
        self.customer_phone.grid(row=1, column=1, pady=5, padx=5)

        ttk.Label(cust_frame, text="বৈধতা (দিন):").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.valid_days = ttk.Entry(cust_frame, width=40)
        self.valid_days.insert(0, "30")
        self.valid_days.grid(row=2, column=1, pady=5, padx=5)

        # Items
        item_frame = ttk.LabelFrame(main_frame, text="আইটেম যোগ করুন", padding=10)
        item_frame.pack(fill=tk.X, pady=(0, 10))

        row = ttk.Frame(item_frame)
        row.pack(fill=tk.X, pady=5)
        ttk.Label(row, text="পণ্য:").pack(side=tk.LEFT)
        self.item_name = ttk.Entry(row, width=20)
        self.item_name.pack(side=tk.LEFT, padx=5)
        ttk.Label(row, text="পরিমাণ:").pack(side=tk.LEFT)
        self.item_qty = ttk.Entry(row, width=8)
        self.item_qty.insert(0, "1")
        self.item_qty.pack(side=tk.LEFT, padx=5)
        ttk.Label(row, text="মূল্য:").pack(side=tk.LEFT)
        self.item_price = ttk.Entry(row, width=10)
        self.item_price.pack(side=tk.LEFT, padx=5)
        ttk.Button(row, text="যোগ", command=self.add_item).pack(side=tk.LEFT, padx=5)

        # Items table
        columns = ('name', 'qty', 'price', 'total')
        self.items_tree = ttk.Treeview(main_frame, columns=columns, show='headings', height=6)
        self.items_tree.heading('name', text='পণ্য')
        self.items_tree.heading('qty', text='পরিমাণ')
        self.items_tree.heading('price', text='মূল্য')
        self.items_tree.heading('total', text='মোট')
        for col in columns:
            self.items_tree.column(col, width=120)
        self.items_tree.pack(fill=tk.X, pady=10)

        self.total_label = ttk.Label(main_frame, text="মোট: 0.00", font=('Arial', 14, 'bold'))
        self.total_label.pack(anchor=tk.E, pady=5)

        # Buttons
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(pady=10)
        ttk.Button(btn_frame, text="কোটেশন তৈরি করুন", command=self.save).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বাতিল", command=self.window.destroy).pack(side=tk.LEFT, padx=5)

    def add_item(self):
        name = self.item_name.get()
        try:
            qty = int(self.item_qty.get() or 1)
            price = float(self.item_price.get() or 0)
        except ValueError:
            messagebox.showerror("ত্রুটি", "সঠিক পরিমাণ এবং মূল্য দিন")
            return

        if not name or price <= 0:
            messagebox.showerror("ত্রুটি", "পণ্যের নাম এবং মূল্য প্রয়োজন")
            return

        total = qty * price
        self.items.append({'name': name, 'quantity': qty, 'unit_price': price, 'total_price': total})
        self.items_tree.insert('', 'end', values=(name, qty, f"{price:.2f}", f"{total:.2f}"))

        grand_total = sum(i['total_price'] for i in self.items)
        self.total_label.config(text=f"মোট: {grand_total:,.2f}")

        self.item_name.delete(0, tk.END)
        self.item_qty.delete(0, tk.END)
        self.item_qty.insert(0, "1")
        self.item_price.delete(0, tk.END)

    def save(self):
        customer_name = self.customer_name.get()
        if not customer_name:
            messagebox.showerror("ত্রুটি", "কাস্টমারের নাম প্রয়োজন")
            return
        if not self.items:
            messagebox.showerror("ত্রুটি", "কমপক্ষে একটি আইটেম যোগ করুন")
            return

        try:
            result = self.quotation_manager.create_quotation(
                customer_name=customer_name,
                customer_phone=self.customer_phone.get(),
                items=self.items,
                valid_days=int(self.valid_days.get() or 30)
            )
            if result.get('success'):
                messagebox.showinfo("সফল", f"কোটেশন তৈরি হয়েছে\nনম্বর: {result.get('quotation_no', '')}")
                if self.callback:
                    self.callback()
                self.window.destroy()
            else:
                messagebox.showerror("ব্যর্থ", result.get('message', 'কোটেশন তৈরি ব্যর্থ'))
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"এরর: {str(e)}")
