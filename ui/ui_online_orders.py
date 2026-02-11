"""অনলাইন অর্ডার ম্যানেজমেন্ট উইন্ডো"""
import tkinter as tk
from tkinter import ttk, messagebox
from online_order_module.online_order import get_online_order_manager
from datetime import datetime


class OnlineOrderWindow:
    """অনলাইন অর্ডার ম্যানেজমেন্ট উইন্ডো"""
    
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("🌐 অনলাইন অর্ডার")
        self.window.geometry("1000x700")
        self.window.state('zoomed')
        
        self.order_manager = get_online_order_manager()
        
        self.setup_ui()
        self.load_orders()
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # শীর্ষ নেভিগেশন
        nav_frame = ttk.Frame(main_frame)
        nav_frame.pack(fill=tk.X, pady=10)
        
        ttk.Label(nav_frame, text="🌐 অনলাইন অর্ডার", font=('Arial', 14, 'bold')).pack(side=tk.LEFT)
        ttk.Button(nav_frame, text="🔄 রিফ্রেশ", command=self.load_orders).pack(side=tk.RIGHT, padx=5)
        ttk.Button(nav_frame, text="✅ সম্পন্ন", command=self.mark_completed).pack(side=tk.RIGHT, padx=5)
        ttk.Button(nav_frame, text="🚚 শিপ করুন", command=self.ship_order).pack(side=tk.RIGHT, padx=5)
        ttk.Button(nav_frame, text="👁️ বিস্তারিত", command=self.view_details).pack(side=tk.RIGHT, padx=5)
        
        # ট্যাব ইন্টারফেস
        self.notebook = ttk.Notebook(main_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True, pady=10)
        
        # সমস্ত অর্ডার ট্যাব
        all_orders_frame = ttk.Frame(self.notebook)
        self.notebook.add(all_orders_frame, text="📋 সমস্ত অর্ডার")
        self.setup_orders_tab(all_orders_frame)
        
        # অপেক্ষমাণ অর্ডার ট্যাব
        pending_frame = ttk.Frame(self.notebook)
        self.notebook.add(pending_frame, text="⏳ অপেক্ষমাণ")
        self.setup_pending_tab(pending_frame)
        
        # শিপিং ট্র্যাক ট্যাব
        shipping_frame = ttk.Frame(self.notebook)
        self.notebook.add(shipping_frame, text="🚚 শিপিং ট্র্যাক")
        self.setup_shipping_tab(shipping_frame)
        
        # পরিসংখ্যান
        stats_frame = ttk.LabelFrame(main_frame, text="📊 পরিসংখ্যান", padding=10)
        stats_frame.pack(fill=tk.X, pady=10)
        
        self.stats_label = ttk.Label(stats_frame, text="অর্ডার লোড হচ্ছে...", font=('Arial', 10))
        self.stats_label.pack(anchor=tk.W)
    
    def setup_orders_tab(self, frame):
        """সমস্ত অর্ডার ট্যাব সেটআপ"""
        columns = ('id', 'customer', 'items', 'total', 'status', 'date')
        self.all_orders_tree = ttk.Treeview(frame, columns=columns, show='headings', height=20)
        
        self.all_orders_tree.heading('id', text='অর্ডার ID')
        self.all_orders_tree.heading('customer', text='গ্রাহক')
        self.all_orders_tree.heading('items', text='পণ্য সংখ্যা')
        self.all_orders_tree.heading('total', text='মোট')
        self.all_orders_tree.heading('status', text='অবস্থা')
        self.all_orders_tree.heading('date', text='তারিখ')
        
        self.all_orders_tree.column('id', width=80)
        self.all_orders_tree.column('customer', width=150)
        self.all_orders_tree.column('items', width=80)
        self.all_orders_tree.column('total', width=100)
        self.all_orders_tree.column('status', width=100)
        self.all_orders_tree.column('date', width=120)
        
        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.all_orders_tree.yview)
        self.all_orders_tree.configure(yscrollcommand=scrollbar.set)
        self.all_orders_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.all_orders_tree.bind('<Double-1>', lambda e: self.view_details())
    
    def setup_pending_tab(self, frame):
        """অপেক্ষমাণ অর্ডার ট্যাব"""
        columns = ('id', 'customer', 'total', 'created', 'action')
        self.pending_tree = ttk.Treeview(frame, columns=columns, show='headings', height=20)
        
        self.pending_tree.heading('id', text='অর্ডার ID')
        self.pending_tree.heading('customer', text='গ্রাহক')
        self.pending_tree.heading('total', text='মোট')
        self.pending_tree.heading('created', text='সৃষ্টি')
        self.pending_tree.heading('action', text='অ্যাকশন')
        
        self.pending_tree.column('id', width=80)
        self.pending_tree.column('customer', width=150)
        self.pending_tree.column('total', width=100)
        self.pending_tree.column('created', width=120)
        self.pending_tree.column('action', width=150)
        
        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.pending_tree.yview)
        self.pending_tree.configure(yscrollcommand=scrollbar.set)
        self.pending_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def setup_shipping_tab(self, frame):
        """শিপিং ট্র্যাক ট্যাব"""
        columns = ('id', 'customer', 'status', 'shipped_date', 'expected')
        self.shipping_tree = ttk.Treeview(frame, columns=columns, show='headings', height=20)
        
        self.shipping_tree.heading('id', text='অর্ডার ID')
        self.shipping_tree.heading('customer', text='গ্রাহক')
        self.shipping_tree.heading('status', text='অবস্থা')
        self.shipping_tree.heading('shipped_date', text='শিপড')
        self.shipping_tree.heading('expected', text='প্রত্যাশিত')
        
        self.shipping_tree.column('id', width=80)
        self.shipping_tree.column('customer', width=150)
        self.shipping_tree.column('status', width=100)
        self.shipping_tree.column('shipped_date', width=120)
        self.shipping_tree.column('expected', width=120)
        
        scrollbar = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=self.shipping_tree.yview)
        self.shipping_tree.configure(yscrollcommand=scrollbar.set)
        self.shipping_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    
    def load_orders(self):
        """অর্ডার লোড করুন"""
        try:
            orders = self.order_manager.get_all_orders()
            
            # সমস্ত অর্ডার লোড করুন
            for item in self.all_orders_tree.get_children():
                self.all_orders_tree.delete(item)
            
            pending_count = 0
            shipped_count = 0
            total_amount = 0
            
            for order in orders:
                status = order.get('status', 'pending')
                self.all_orders_tree.insert('', 'end', values=(
                    order['id'],
                    order.get('customer_name', 'Unknown'),
                    len(order.get('items', [])),
                    f"৳{order.get('total_amount', 0):.2f}",
                    self.get_status_text(status),
                    order.get('created_at', '')[:10]
                ))
                
                if status == 'pending':
                    pending_count += 1
                    self.pending_tree.insert('', 'end', values=(
                        order['id'],
                        order.get('customer_name', 'Unknown'),
                        f"৳{order.get('total_amount', 0):.2f}",
                        order.get('created_at', '')[:10],
                        "শিপ করুন"
                    ))
                elif status == 'shipped':
                    shipped_count += 1
                    self.shipping_tree.insert('', 'end', values=(
                        order['id'],
                        order.get('customer_name', 'Unknown'),
                        self.get_status_text(status),
                        order.get('shipped_at', '')[:10],
                        order.get('expected_delivery', '')[:10]
                    ))
                
                total_amount += order.get('total_amount', 0)
            
            # পরিসংখ্যান আপডেট করুন
            self.stats_label.config(
                text=f"মোট অর্ডার: {len(orders)} | অপেক্ষমাণ: {pending_count} | শিপড: {shipped_count} | মোট রাজস্ব: ৳{total_amount:,.2f}"
            )
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"অর্ডার লোড ব্যর্থ: {str(e)}")
    
    def view_details(self):
        """বিস্তারিত দেখুন"""
        selection = self.all_orders_tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "অর্ডার নির্বাচন করুন")
            return
        
        order_id = self.all_orders_tree.item(selection[0])['values'][0]
        try:
            order = self.order_manager.get_order(order_id)
            OrderDetailsDialog(self.window, order)
        except Exception as e:
            messagebox.showerror("ত্রুটি", str(e))
    
    def ship_order(self):
        """অর্ডার শিপ করুন"""
        selection = self.all_orders_tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "অর্ডার নির্বাচন করুন")
            return
        
        order_id = self.all_orders_tree.item(selection[0])['values'][0]
        
        if messagebox.askyesno("নিশ্চিত করুন", f"অর্ডার #{order_id} শিপ করতে চান?"):
            try:
                result = self.order_manager.update_order_status(order_id, 'shipped')
                if result:
                    self.load_orders()
                    messagebox.showinfo("সফল", "অর্ডার শিপ হয়েছে")
                else:
                    messagebox.showerror("ত্রুটি", "শিপিং ব্যর্থ")
            except Exception as e:
                messagebox.showerror("ত্রুটি", str(e))
    
    def mark_completed(self):
        """অর্ডার সম্পন্ন করুন"""
        selection = self.all_orders_tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "অর্ডার নির্বাচন করুন")
            return
        
        order_id = self.all_orders_tree.item(selection[0])['values'][0]
        
        if messagebox.askyesno("নিশ্চিত করুন", f"অর্ডার #{order_id} সম্পন্ন করতে চান?"):
            try:
                result = self.order_manager.update_order_status(order_id, 'completed')
                if result:
                    self.load_orders()
                    messagebox.showinfo("সফল", "অর্ডার সম্পন্ন হয়েছে")
                else:
                    messagebox.showerror("ত্রুটি", "আপডেট ব্যর্থ")
            except Exception as e:
                messagebox.showerror("ত্রুটি", str(e))
    
    @staticmethod
    def get_status_text(status):
        """অবস্থা টেক্সট পান"""
        status_map = {
            'pending': '⏳ অপেক্ষমাণ',
            'shipped': '🚚 শিপড',
            'completed': '✅ সম্পন্ন',
            'cancelled': '❌ বাতিল'
        }
        return status_map.get(status, status)


class OrderDetailsDialog:
    """অর্ডার বিস্তারিত ডায়ালগ"""
    
    def __init__(self, parent, order):
        self.window = tk.Toplevel(parent)
        self.window.title(f"অর্ডার #{order['id']} - বিস্তারিত")
        self.window.geometry("600x500")
        self.window.transient(parent)
        self.order = order
        
        self.setup_ui()
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # অর্ডার তথ্য
        info_frame = ttk.LabelFrame(main_frame, text="অর্ডার তথ্য", padding=10)
        info_frame.pack(fill=tk.X, pady=10)
        
        order_info = f"""
        অর্ডার ID: {self.order.get('id', 'N/A')}
        গ্রাহক: {self.order.get('customer_name', 'Unknown')}
        ইমেইল: {self.order.get('customer_email', 'N/A')}
        ফোন: {self.order.get('customer_phone', 'N/A')}
        অবস্থা: {self.order.get('status', 'pending')}
        তৈরি: {self.order.get('created_at', 'N/A')}
        """
        
        ttk.Label(info_frame, text=order_info, justify=tk.LEFT).pack(anchor=tk.W)
        
        # আইটেম তালিকা
        items_frame = ttk.LabelFrame(main_frame, text="পণ্য", padding=10)
        items_frame.pack(fill=tk.BOTH, expand=True, pady=10)
        
        columns = ('product', 'qty', 'price', 'total')
        self.items_tree = ttk.Treeview(items_frame, columns=columns, show='headings', height=10)
        
        self.items_tree.heading('product', text='পণ্য')
        self.items_tree.heading('qty', text='পরিমাণ')
        self.items_tree.heading('price', text='মূল্য')
        self.items_tree.heading('total', text='মোট')
        
        self.items_tree.column('product', width=250)
        self.items_tree.column('qty', width=60)
        self.items_tree.column('price', width=80)
        self.items_tree.column('total', width=100)
        
        for item in self.order.get('items', []):
            self.items_tree.insert('', 'end', values=(
                item.get('product_name', 'Unknown'),
                item.get('quantity', 0),
                f"৳{item.get('unit_price', 0):.2f}",
                f"৳{item.get('total_price', 0):.2f}"
            ))
        
        scrollbar = ttk.Scrollbar(items_frame, orient=tk.VERTICAL, command=self.items_tree.yview)
        self.items_tree.configure(yscrollcommand=scrollbar.set)
        self.items_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # মোট
        total_frame = ttk.Frame(main_frame)
        total_frame.pack(fill=tk.X, pady=10)
        
        ttk.Label(total_frame, text=f"মোট: ৳{self.order.get('total_amount', 0):,.2f}", 
                 font=('Arial', 12, 'bold')).pack(side=tk.RIGHT)
