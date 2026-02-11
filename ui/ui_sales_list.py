"""SmartShop POS - Sales List Window"""
import tkinter as tk
from tkinter import ttk, messagebox
from sale.sale import get_sale_manager
from datetime import datetime, timedelta

class SalesListWindow:
    """Window to display sales list and today's sales"""
    def __init__(self, parent, today_only=False):
        self.window = tk.Toplevel(parent)
        self.window.title("বিক্রয় তালিকা" if not today_only else "আজকের বিক্রয়")
        self.window.geometry("1300x700")
        
        self.sale_manager = get_sale_manager()
        self.today_only = today_only
        
        self.setup_ui()
        self.load_sales()
    
    def setup_ui(self):
        """Setup UI components"""
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Title
        title = "আজকের বিক্রয়" if self.today_only else "বিক্রয় তালিকা"
        tk.Label(main_frame, text=f"💰 {title}", font=('Arial', 18, 'bold'), fg='#2563eb').pack(pady=10)
        
        # Filter frame
        filter_frame = ttk.Frame(main_frame)
        filter_frame.pack(fill=tk.X, pady=10)
        
        if not self.today_only:
            ttk.Label(filter_frame, text="শুরুর তারিখ:", font=('Arial', 11)).pack(side=tk.LEFT, padx=5)
            self.start_date_var = tk.StringVar(value=(datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'))
            ttk.Entry(filter_frame, textvariable=self.start_date_var, width=15).pack(side=tk.LEFT, padx=5)
            
            ttk.Label(filter_frame, text="শেষ তারিখ:", font=('Arial', 11)).pack(side=tk.LEFT, padx=5)
            self.end_date_var = tk.StringVar(value=datetime.now().strftime('%Y-%m-%d'))
            ttk.Entry(filter_frame, textvariable=self.end_date_var, width=15).pack(side=tk.LEFT, padx=5)
            
            ttk.Button(filter_frame, text="খুঁজুন", command=self.load_sales).pack(side=tk.LEFT, padx=5)
        
        ttk.Button(filter_frame, text="রিফ্রেশ", command=self.load_sales).pack(side=tk.LEFT, padx=5)
        
        # Stats frame
        stats_frame = ttk.LabelFrame(main_frame, text="সারাংশ", padding=10)
        stats_frame.pack(fill=tk.X, pady=10)
        
        self.stats_labels = {}
        stats = ['মোট বিক্রয়', 'মোট টাকা', 'গড় বিক্রয়', 'প্রাপ্ত টাকা', 'বাকি টাকা']
        for i, stat in enumerate(stats):
            ttk.Label(stats_frame, text=f"{stat}:", font=('Arial', 10, 'bold')).grid(row=0, column=i*2, padx=10, sticky=tk.W)
            label = ttk.Label(stats_frame, text="০", font=('Arial', 11, 'bold'), foreground='#2563eb')
            label.grid(row=0, column=i*2+1, padx=10, sticky=tk.W)
            self.stats_labels[stat] = label
        
        # Table frame
        table_frame = ttk.Frame(main_frame)
        table_frame.pack(fill=tk.BOTH, expand=True, pady=10)
        
        columns = ('id', 'invoice', 'customer', 'amount', 'paid', 'due', 'method', 'user', 'date')
        self.tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=25)
        
        self.tree.heading('id', text='ID')
        self.tree.heading('invoice', text='ইনভয়েস')
        self.tree.heading('customer', text='কাস্টমার')
        self.tree.heading('amount', text='মোট টাকা')
        self.tree.heading('paid', text='প্রাপ্ত')
        self.tree.heading('due', text='বাকি')
        self.tree.heading('method', text='পেমেন্ট')
        self.tree.heading('user', text='ইউজার')
        self.tree.heading('date', text='তারিখ')
        
        self.tree.column('id', width=50)
        self.tree.column('invoice', width=80)
        self.tree.column('customer', width=120)
        self.tree.column('amount', width=100)
        self.tree.column('paid', width=100)
        self.tree.column('due', width=100)
        self.tree.column('method', width=80)
        self.tree.column('user', width=100)
        self.tree.column('date', width=100)
        
        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def load_sales(self):
        """Load sales data"""
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        try:
            if self.today_only:
                sales = self.sale_manager.get_today_sales()
            else:
                start_date = self.start_date_var.get() if hasattr(self, 'start_date_var') else None
                end_date = self.end_date_var.get() if hasattr(self, 'end_date_var') else None
                sales = self.sale_manager.get_all_sales()
            
            total_amount = 0
            total_paid = 0
            total_due = 0
            
            for s in sales:
                self.tree.insert('', 'end', values=(
                    s['id'],
                    s.get('invoice_no', 'N/A'),
                    s.get('customer_name', 'অজানা'),
                    f"৳{s.get('total_amount', 0):.2f}",
                    f"৳{s.get('paid_amount', 0):.2f}",
                    f"৳{s.get('due_amount', 0):.2f}",
                    s.get('payment_method', 'cash'),
                    s.get('user_name', 'N/A'),
                    s.get('created_at', '')[:10]
                ))
                
                total_amount += s.get('total_amount', 0)
                total_paid += s.get('paid_amount', 0)
                total_due += s.get('due_amount', 0)
            
            # Update stats
            num_sales = len(sales)
            avg_sale = total_amount / num_sales if num_sales > 0 else 0
            
            self.stats_labels['মোট বিক্রয়'].config(text=str(num_sales))
            self.stats_labels['মোট টাকা'].config(text=f"৳{total_amount:,.2f}")
            self.stats_labels['গড় বিক্রয়'].config(text=f"৳{avg_sale:,.2f}")
            self.stats_labels['প্রাপ্ত টাকা'].config(text=f"৳{total_paid:,.2f}")
            self.stats_labels['বাকি টাকা'].config(text=f"৳{total_due:,.2f}")
        
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"বিক্রয় লোড করতে ব্যর্থ: {str(e)}")
