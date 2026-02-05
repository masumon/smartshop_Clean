"""SmartShop POS - Services Window"""
import tkinter as tk
from tkinter import ttk, messagebox
from service.service import get_service_manager
from customer.customer import get_customer_manager
from product.product import get_product_manager
from datetime import datetime

class ServicesWindow:
    def __init__(self, parent):
        # Check if parent is a Tk window or a Frame
        if isinstance(parent, tk.Toplevel) or isinstance(parent, tk.Tk):
            self.window = parent
            self.is_standalone = False
        else:
            # Parent is a frame, create inside it
            self.window = parent
            self.is_standalone = False
        
        if isinstance(parent, (tk.Toplevel, tk.Tk)):
            self.window.title("সার্ভিস ম্যানেজমেন্ট")
            self.window.geometry("1300x750")
        
        self.service_manager = get_service_manager()
        self.customer_manager = get_customer_manager()
        self.setup_ui()
        self.load_services()
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        tk.Label(main_frame, text="🔧 সার্ভিস রিকোয়েস্ট", font=('Arial', 18, 'bold'), fg='#2563eb').pack(pady=10)
        
        # Filter frame
        filter_frame = ttk.Frame(self.window)
        filter_frame.pack(fill=tk.X, padx=20, pady=10)
        
        ttk.Label(filter_frame, text="স্ট্যাটাস ফিল্টার:", font=('Arial', 11)).pack(side=tk.LEFT, padx=5)
        self.status_var = tk.StringVar(value="সব")
        status_options = ttk.Combobox(filter_frame, textvariable=self.status_var, 
                                     values=["সব", "pending", "in_progress", "completed", "cancelled"], 
                                     state="readonly", width=15)
        status_options.pack(side=tk.LEFT, padx=5)
        status_options.bind("<<ComboboxSelected>>", lambda e: self.load_services())
        
        # Button frame
        btn_frame = ttk.Frame(self.window)
        btn_frame.pack(fill=tk.X, padx=20, pady=10)
        ttk.Button(btn_frame, text="+ নতুন সার্ভিস", command=self.add_service).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="সম্পাদনা", command=self.edit_service).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="সম্পন্ন করুন", command=self.complete_service).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="রিফ্রেশ", command=self.load_services).pack(side=tk.LEFT, padx=5)
        
        # Table frame
        table_frame = ttk.Frame(self.window)
        table_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        
        columns = ('id', 'customer', 'product', 'issue', 'charges', 'status', 'date')
        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=20)
        self.tree.heading('id', text='ID')
        self.tree.heading('customer', text='কাস্টমার')
        self.tree.heading('product', text='পণ্য')
        self.tree.heading('issue', text='সমস্যা')
        self.tree.heading('charges', text='চার্জ')
        self.tree.heading('status', text='স্ট্যাটাস')
        self.tree.heading('date', text='তারিখ')
        
        self.tree.column('id', width=40)
        self.tree.column('customer', width=120)
        self.tree.column('product', width=100)
        self.tree.column('issue', width=300)
        self.tree.column('charges', width=80)
        self.tree.column('status', width=100)
        self.tree.column('date', width=100)
        
        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def load_services(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        try:
            status_filter = self.status_var.get()
            if status_filter == "সব":
                services = self.service_manager.get_all_services()
            else:
                services = self.service_manager.get_all_services(status_filter)
            
            for s in services:
                status_text = s.get('status', 'pending')
                self.tree.insert('', 'end', values=(
                    s['id'], 
                    s.get('customer_name', 'N/A'), 
                    s.get('product_name', 'N/A'), 
                    s.get('issue_description', '')[:40], 
                    f"৳{s.get('service_charges', 0):.2f}",
                    status_text, 
                    s.get('created_at', '')[:10]
                ))
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"সার্ভিস লোড করতে ব্যর্থ: {str(e)}")
    
    def add_service(self):
        AddServiceWindow(self.window, callback=self.load_services)
    
    def edit_service(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "সার্ভিস নির্বাচন করুন")
            return
        
        service_id = self.tree.item(selection[0])['values'][0]
        service = self.service_manager.get_service(service_id)
        if service:
            EditServiceWindow(self.window, service, callback=self.load_services)
    
    def complete_service(self):
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "সার্ভিস নির্বাচন করুন")
            return
        
        service_id = self.tree.item(selection[0])['values'][0]
        if messagebox.askyesno("নিশ্চিত", "এই সার্ভিসটি সম্পন্ন করবেন?"):
            result = self.service_manager.update_service_status(service_id, 'completed')
            if result['success']:
                messagebox.showinfo("সফল", "সার্ভিস সম্পন্ন হয়েছে")
                self.load_services()
            else:
                messagebox.showerror("ব্যর্থ", result.get('message', 'অজানা ত্রুটি'))

class AddServiceWindow:
    def __init__(self, parent, callback=None):
        self.window = tk.Toplevel(parent)
        self.window.title("নতুন সার্ভিস রিকোয়েস্ট")
        self.window.geometry("700x600")
        self.window.transient(parent)
        self.window.grab_set()
        
        self.service_manager = get_service_manager()
        self.customer_manager = get_customer_manager()
        self.product_manager = get_product_manager()
        self.callback = callback
        
        self.setup_ui()
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        ttk.Label(main_frame, text="নতুন সার্ভিস রিকোয়েস্ট", font=('Arial', 14, 'bold')).pack(pady=(0, 20))
        
        # Customer selection
        ttk.Label(main_frame, text="কাস্টমার:*", font=('Arial', 11)).pack(anchor=tk.W, pady=(10, 5))
        self.customer_var = tk.StringVar()
        self.customer_combo = ttk.Combobox(main_frame, textvariable=self.customer_var, width=40, state="readonly")
        self.customer_combo.pack(fill=tk.X, pady=5)
        self.load_customers()
        
        # Product selection
        ttk.Label(main_frame, text="পণ্য:*", font=('Arial', 11)).pack(anchor=tk.W, pady=(10, 5))
        self.product_var = tk.StringVar()
        self.product_combo = ttk.Combobox(main_frame, textvariable=self.product_var, width=40, state="readonly")
        self.product_combo.pack(fill=tk.X, pady=5)
        self.load_products()
        
        # Issue description
        ttk.Label(main_frame, text="সমস্যার বিবরণ:*", font=('Arial', 11)).pack(anchor=tk.W, pady=(10, 5))
        self.issue_text = tk.Text(main_frame, width=50, height=5, font=('Arial', 10))
        self.issue_text.pack(fill=tk.X, pady=5)
        
        # Service charges
        ttk.Label(main_frame, text="সার্ভিস চার্জ (অনুমানিত):", font=('Arial', 11)).pack(anchor=tk.W, pady=(10, 5))
        self.charges_var = tk.StringVar(value="0")
        ttk.Entry(main_frame, textvariable=self.charges_var, width=40).pack(fill=tk.X, pady=5)
        
        # Button frame
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=20)
        ttk.Button(btn_frame, text="সংরক্ষণ", command=self.save_service).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বাতিল", command=self.window.destroy).pack(side=tk.LEFT, padx=5)
    
    def load_customers(self):
        try:
            customers = self.customer_manager.get_all_customers()
            customer_names = [c['name'] for c in customers]
            self.customer_combo['values'] = customer_names
            self.customers_data = {c['name']: c for c in customers}
        except:
            pass
    
    def load_products(self):
        try:
            products = self.product_manager.get_all_products()
            product_names = [p['name'] for p in products]
            self.product_combo['values'] = product_names
            self.products_data = {p['name']: p for p in products}
        except:
            pass
    
    def save_service(self):
        customer_name = self.customer_var.get()
        product_name = self.product_var.get()
        issue = self.issue_text.get('1.0', 'end-1c')
        charges = float(self.charges_var.get() or 0)
        
        if not customer_name or not issue:
            messagebox.showerror("ত্রুটি", "কাস্টমার এবং সমস্যা লিখুন")
            return
        
        try:
            customer_id = self.customers_data.get(customer_name, {}).get('id')
            product_id = self.products_data.get(product_name, {}).get('id') if product_name else None
            
            result = self.service_manager.create_service(
                customer_id=customer_id,
                product_id=product_id,
                issue_description=issue,
                service_charges=charges
            )
            
            if result['success']:
                messagebox.showinfo("সফল", f"সার্ভিস রিকোয়েস্ট তৈরি হয়েছে: {result['service_no']}")
                if self.callback:
                    self.callback()
                self.window.destroy()
            else:
                messagebox.showerror("ব্যর্থ", result.get('message', 'অজানা ত্রুটি'))
        except Exception as e:
            messagebox.showerror("ত্রুটি", str(e))

class EditServiceWindow:
    def __init__(self, parent, service, callback=None):
        self.window = tk.Toplevel(parent)
        self.window.title("সার্ভিস সম্পাদনা")
        self.window.geometry("700x600")
        self.window.transient(parent)
        self.window.grab_set()
        
        self.service = service
        self.service_manager = get_service_manager()
        self.callback = callback
        
        self.setup_ui()
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        ttk.Label(main_frame, text="সার্ভিস সম্পাদনা", font=('Arial', 14, 'bold')).pack(pady=(0, 20))
        
        # Display information
        ttk.Label(main_frame, text=f"সার্ভিস নম্বর: {self.service.get('service_no', 'N/A')}", font=('Arial', 10)).pack(anchor=tk.W, pady=5)
        ttk.Label(main_frame, text=f"কাস্টমার: {self.service.get('customer_name', 'N/A')}", font=('Arial', 10)).pack(anchor=tk.W, pady=5)
        ttk.Label(main_frame, text=f"পণ্য: {self.service.get('product_name', 'N/A')}", font=('Arial', 10)).pack(anchor=tk.W, pady=5)
        
        # Status selection
        ttk.Label(main_frame, text="স্ট্যাটাস:", font=('Arial', 11)).pack(anchor=tk.W, pady=(20, 5))
        self.status_var = tk.StringVar(value=self.service.get('status', 'pending'))
        status_combo = ttk.Combobox(main_frame, textvariable=self.status_var, 
                                   values=["pending", "in_progress", "waiting_parts", "completed", "cancelled"],
                                   state="readonly", width=40)
        status_combo.pack(fill=tk.X, pady=5)
        
        # Service charges
        ttk.Label(main_frame, text="সার্ভিস চার্জ:", font=('Arial', 11)).pack(anchor=tk.W, pady=(10, 5))
        self.charges_var = tk.StringVar(value=str(self.service.get('service_charges', 0)))
        ttk.Entry(main_frame, textvariable=self.charges_var, width=40).pack(fill=tk.X, pady=5)
        
        # Notes
        ttk.Label(main_frame, text="নোট:", font=('Arial', 11)).pack(anchor=tk.W, pady=(10, 5))
        self.notes_text = tk.Text(main_frame, width=50, height=5, font=('Arial', 10))
        self.notes_text.pack(fill=tk.X, pady=5)
        
        # Button frame
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=20)
        ttk.Button(btn_frame, text="সংরক্ষণ", command=self.save_changes).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বাতিল", command=self.window.destroy).pack(side=tk.LEFT, padx=5)
    
    def save_changes(self):
        try:
            status = self.status_var.get()
            charges = float(self.charges_var.get() or 0)
            
            # Update status
            self.service_manager.update_service_status(self.service['id'], status)
            
            # Update charges
            self.service_manager.update_service_charges(self.service['id'], charges)
            
            messagebox.showinfo("সফল", "সার্ভিস আপডেট হয়েছে")
            if self.callback:
                self.callback()
            self.window.destroy()
        except Exception as e:
            messagebox.showerror("ত্রুটি", str(e))
