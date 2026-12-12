"""SmartShop POS - Sales Window"""
import tkinter as tk
from tkinter import ttk, messagebox
from sale.sale_cart import SaleCart
from sale.sale import get_sale_manager
from product.product import get_product_manager
from customer.customer import get_customer_manager
from auth.login import get_login_manager
from utils import format_currency

class SalesWindow:
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("🛒 বিক্রয় করুন (Sales) — F2 বারকোড, F9 সম্পূর্ণ")
        # Responsive: fit the screen, keep a usable minimum.
        try:
            from ui.ui_theme import clamped_geometry
            _w, _h = clamped_geometry(
                self.window.winfo_screenwidth(),
                self.window.winfo_screenheight(), 1400, 800)
            self.window.geometry(f"{_w}x{_h}")
            self.window.minsize(min(900, _w), min(600, _h))
        except Exception:
            self.window.geometry("1400x800")
        try:
            # 'zoomed' is Windows-only; on Linux/X11 it raises TclError
            # and would crash the sales window before it opens.
            self.window.state('zoomed')
        except tk.TclError:
            pass
        self.cart = SaleCart()
        self.sale_manager = get_sale_manager()
        self.product_manager = get_product_manager()
        self.customer_manager = get_customer_manager()
        self.login_manager = get_login_manager()
        self.selected_customer = None
        self._products_cache = []
        self.setup_ui()
        self._bind_sales_shortcuts()
        self.window.after(500, self.load_products)  # বিলম্বে পণ্য লোড করুন
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        top_frame = ttk.Frame(main_frame)
        top_frame.pack(fill=tk.X, pady=10)
        ttk.Label(top_frame, text="কাস্টমার:", font=('Arial', 11, 'bold')).pack(side=tk.LEFT, padx=5)
        self.customer_var = tk.StringVar(value="Walk-in Customer")
        ttk.Entry(top_frame, textvariable=self.customer_var, width=30).pack(side=tk.LEFT, padx=5)
        ttk.Button(top_frame, text="খুঁজুন", command=self.search_customer).pack(side=tk.LEFT, padx=5)
        
        ttk.Label(top_frame, text="📷 বারকোড (F2):",
                  font=('Arial', 12, 'bold')).pack(side=tk.LEFT, padx=(20, 5))
        self.barcode_var = tk.StringVar()
        self.barcode_entry = ttk.Entry(
            top_frame, textvariable=self.barcode_var, width=22,
            font=('Arial', 13, 'bold'))
        self.barcode_entry.pack(side=tk.LEFT, padx=5)
        self.barcode_entry.bind('<Return>', self.scan_barcode)

        ttk.Label(top_frame, text="পণ্য খুঁজুন:", font=('Arial', 11, 'bold')).pack(side=tk.LEFT, padx=(20, 5))
        self.product_search_var = tk.StringVar()
        product_search = ttk.Entry(top_frame, textvariable=self.product_search_var, width=32)
        product_search.pack(side=tk.LEFT, padx=5)
        product_search.bind('<KeyRelease>', self.search_products)
        self.product_search_entry = product_search
        ttk.Button(top_frame, text="↻ রিফ্রেশ",
                   command=self.load_products).pack(side=tk.LEFT, padx=5)

        # Fast-feedback status line (no popup per scanned item) +
        # honest offline note: sales never wait for the network.
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill=tk.X)
        self.status_label = ttk.Label(
            status_frame,
            text="বারকোড স্ক্যান করুন বা পণ্যে ডাবল-ক্লিক করুন — "
                 "অফলাইনেও বিক্রয় চলবে, সিঙ্ক পরে হবে।",
            font=('Arial', 11))
        self.status_label.pack(side=tk.LEFT, padx=5)
        
        middle_frame = ttk.Frame(main_frame)
        middle_frame.pack(fill=tk.BOTH, expand=True, pady=10)
        
        left_frame = ttk.LabelFrame(middle_frame, text="পণ্য তালিকা", padding=10)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
        
        columns = ('id', 'name', 'barcode', 'price', 'stock')
        self.product_tree = ttk.Treeview(left_frame, columns=columns, show='headings', height=20)
        self.product_tree.heading('id', text='আইডি')
        self.product_tree.heading('name', text='পণ্য')
        self.product_tree.heading('barcode', text='বারকোড')
        self.product_tree.heading('price', text='মূল্য')
        self.product_tree.heading('stock', text='স্টক')
        self.product_tree.column('id', width=60)
        self.product_tree.column('name', width=280, stretch=True)
        self.product_tree.column('barcode', width=140)
        self.product_tree.column('price', width=100)
        self.product_tree.column('stock', width=80)
        
        product_scroll = ttk.Scrollbar(left_frame, orient=tk.VERTICAL, command=self.product_tree.yview)
        self.product_tree.configure(yscrollcommand=product_scroll.set)
        self.product_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        product_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.product_tree.bind('<Double-1>', self.add_to_cart)
        self.product_tree.bind('<Return>', self.add_to_cart)
        
        right_frame = ttk.LabelFrame(middle_frame, text="বিক্রয় কার্ট", padding=10)
        right_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        cart_columns = ('product', 'qty', 'price', 'total')
        self.cart_tree = ttk.Treeview(right_frame, columns=cart_columns, show='headings', height=15)
        self.cart_tree.heading('product', text='পণ্য')
        self.cart_tree.heading('qty', text='পরিমাণ')
        self.cart_tree.heading('price', text='মূল্য')
        self.cart_tree.heading('total', text='মোট')
        self.cart_tree.column('product', width=250)
        self.cart_tree.column('qty', width=80)
        self.cart_tree.column('price', width=100)
        self.cart_tree.column('total', width=100)
        
        cart_scroll = ttk.Scrollbar(right_frame, orient=tk.VERTICAL, command=self.cart_tree.yview)
        self.cart_tree.configure(yscrollcommand=cart_scroll.set)
        self.cart_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        cart_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        
        cart_btn_frame = ttk.Frame(right_frame)
        cart_btn_frame.pack(fill=tk.X, pady=10)
        ttk.Button(cart_btn_frame, text="➕ পরিমাণ বাড়ান (+)",
                   command=self.increase_qty).pack(side=tk.LEFT, padx=5)
        ttk.Button(cart_btn_frame, text="➖ কমান (-)",
                   command=self.decrease_qty).pack(side=tk.LEFT, padx=5)
        ttk.Button(cart_btn_frame, text="🗑️ মুছুন (Delete)",
                   command=self.remove_from_cart).pack(side=tk.LEFT, padx=5)
        
        bottom_frame = ttk.Frame(main_frame)
        bottom_frame.pack(fill=tk.X, pady=10)
        
        total_frame = tk.LabelFrame(bottom_frame, text="মোট হিসাব", font=('Arial', 11, 'bold'), padx=20, pady=10)
        total_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
        
        subtotal_row = ttk.Frame(total_frame)
        subtotal_row.pack(fill=tk.X, pady=5)
        ttk.Label(subtotal_row, text="সাবটোটাল:", font=('Arial', 12)).pack(side=tk.LEFT)
        self.subtotal_label = ttk.Label(subtotal_row, text="৳ 0.00", font=('Arial', 12, 'bold'))
        self.subtotal_label.pack(side=tk.LEFT, padx=(20, 0))
        
        discount_row = ttk.Frame(total_frame)
        discount_row.pack(fill=tk.X, pady=5)
        ttk.Label(discount_row, text="ছাড়:", font=('Arial', 12)).pack(side=tk.LEFT)
        self.discount_var = tk.StringVar(value="0")
        discount_spinbox = ttk.Spinbox(discount_row, from_=0, to=10000, textvariable=self.discount_var, width=10)
        discount_spinbox.pack(side=tk.LEFT, padx=10)
        discount_spinbox.bind('<KeyRelease>', lambda e: self.update_total())
        
        grand_total_row = ttk.Frame(total_frame)
        grand_total_row.pack(fill=tk.X, pady=5)
        ttk.Label(grand_total_row, text="মোট:", font=('Arial', 12, 'bold')).pack(side=tk.LEFT)
        self.grand_total_label = ttk.Label(grand_total_row, text="৳ 0.00", font=('Arial', 12, 'bold'), foreground='red')
        self.grand_total_label.pack(side=tk.LEFT, padx=(20, 0))
        
        payment_frame = tk.LabelFrame(bottom_frame, text="পেমেন্ট", font=('Arial', 11, 'bold'), padx=20, pady=10)
        payment_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        payment_row = ttk.Frame(payment_frame)
        payment_row.pack(fill=tk.X, pady=5)
        ttk.Label(payment_row, text="পদ্ধতি:", font=('Arial', 11)).pack(side=tk.LEFT)
        self.payment_method = tk.StringVar(value="নগদ")
        ttk.Combobox(payment_row, textvariable=self.payment_method, values=['নগদ', 'কার্ড', 'মোবাইল', 'বাকি', 'চেক'], state='readonly', width=20).pack(side=tk.LEFT, padx=10)
        
        paid_row = ttk.Frame(payment_frame)
        paid_row.pack(fill=tk.X, pady=5)
        ttk.Label(paid_row, text="প্রদত্ত:", font=('Arial', 11)).pack(side=tk.LEFT)
        self.paid_var = tk.StringVar(value="0")
        paid_entry = ttk.Entry(paid_row, textvariable=self.paid_var, width=20)
        paid_entry.pack(side=tk.LEFT, padx=10)
        paid_entry.bind('<KeyRelease>', lambda e: self.calculate_change())
        
        change_row = ttk.Frame(payment_frame)
        change_row.pack(fill=tk.X, pady=5)
        ttk.Label(change_row, text="পরিবর্তন:", font=('Arial', 11)).pack(side=tk.LEFT)
        self.change_label = ttk.Label(change_row, text="৳ 0.00", font=('Arial', 11, 'bold'))
        self.change_label.pack(side=tk.LEFT, padx=(10, 0))
        
        button_frame = ttk.Frame(payment_frame)
        button_frame.pack(fill=tk.X, pady=10)
        ttk.Button(button_frame, text="✅ বিক্রয় সম্পূর্ণ করুন (F9)",
                   style='Accent.TButton',
                   command=self.complete_sale).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="↺ রিসেট (Esc)",
                   command=self.reset_form).pack(side=tk.LEFT, padx=5)
    
    def _show_products(self, products):
        for item in self.product_tree.get_children():
            self.product_tree.delete(item)
        for prod in products or []:
            self.product_tree.insert('', 'end', values=(
                prod['id'],
                prod['name'],
                prod.get('barcode') or '—',
                f"৳{float(prod['sale_price']):.2f}",
                int(prod['stock_quantity']),
            ))

    def load_products(self):
        """সমস্ত পণ্য লোড করুন (ক্যাশে রাখা হয় দ্রুত খোঁজার জন্য)"""
        try:
            self._products_cache = list(
                self.product_manager.get_all_products() or [])
            self._show_products(self._products_cache)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"পণ্য লোড ব্যর্থ: {str(e)}")

    def find_product_exact(self, code):
        """Exact barcode (then exact id) match from cache/manager."""
        code = str(code or '').strip()
        if not code:
            return None
        for prod in self._products_cache:
            if str(prod.get('barcode') or '').strip() == code:
                return prod
        getter = getattr(self.product_manager, 'get_product_by_barcode',
                         None)
        if callable(getter):
            try:
                found = getter(code)
            except Exception:
                found = None
            if found:
                return found
        if code.isdigit():
            for prod in self._products_cache:
                if str(prod.get('id')) == code:
                    return prod
        return None

    def scan_barcode(self, event=None):
        """Scanner Enter: exact barcode -> cart, ready for next scan."""
        code = self.barcode_var.get().strip()
        self.barcode_var.set('')
        product = self.find_product_exact(code)
        if not product:
            self._set_status(
                f"⚠️ বারকোড '{code}' পাওয়া যায়নি — সংযোগ বাকি নয়, "
                "পণ্যটি তালিকায় নেই; নাম দিয়ে খুঁজুন।")
            self.barcode_entry.focus_set()
            return False
        added = self._add_product_to_cart(product)
        self.barcode_entry.focus_set()
        return added

    def _set_status(self, text):
        label = getattr(self, 'status_label', None)
        if label is not None:
            try:
                label.config(text=text)
            except Exception:
                pass

    def _bind_sales_shortcuts(self):
        """F2 barcode focus, F9 complete, Esc reset search, cart keys."""
        bindings = {
            '<F2>': lambda e=None: self.barcode_entry.focus_set(),
            '<F9>': lambda e=None: self.complete_sale(),
            '<Control-Return>': lambda e=None: self.complete_sale(),
            '<Escape>': lambda e=None: (
                self.product_search_var.set(''), self.search_products(),
                self.barcode_entry.focus_set()),
        }
        for sequence, handler in bindings.items():
            try:
                self.window.bind(sequence, handler)
            except Exception:
                pass
        self.cart_tree.bind('<Delete>', lambda e: self.remove_from_cart())
        self.cart_tree.bind('<plus>', lambda e: self.increase_qty())
        self.cart_tree.bind('<minus>', lambda e: self.decrease_qty())
        self.barcode_entry.focus_set()
        return tuple(bindings)
    
    def search_products(self, event=None):
        """পণ্য খুঁজুন — ক্যাশ থেকে, প্রতি অক্ষরে ডাটাবেস নয় (দ্রুত)।"""
        search_text = self.product_search_var.get().strip().lower()
        if not self._products_cache:
            self.load_products()
        if not search_text:
            self._show_products(self._products_cache)
            return
        matches = []
        for prod in self._products_cache:
            barcode = str(prod.get('barcode') or '').lower()
            if (search_text in str(prod['name']).lower()
                    or search_text in str(prod['id'])
                    or (barcode and search_text in barcode)):
                matches.append(prod)
        self._show_products(matches)
    
    def add_to_cart(self, event=None):
        """কার্টে পণ্য যোগ করুন"""
        try:
            selection = self.product_tree.selection()
            if not selection:
                messagebox.showwarning("সতর্কতা", "পণ্য নির্বাচন করুন")
                return
            
            product_id = self.product_tree.item(selection[0])['values'][0]
            product_id = int(product_id)
            product = self.product_manager.get_product_by_id(product_id)
            
            if not product:
                messagebox.showerror("ত্রুটি", "পণ্য পাওয়া যায়নি")
                return
            self._add_product_to_cart(product)
        except Exception as e:
            import traceback
            messagebox.showerror("ত্রুটি", f"কার্টে যোগ ব্যর্থ: {str(e)}\n\n{traceback.format_exc()}")
    
    def _add_product_to_cart(self, product):
        """Add one unit; status line confirms (no popup slows the queue)."""
        if int(product['stock_quantity']) <= 0:
            messagebox.showwarning(
                "স্টক নেই", f"পণ্য '{product['name']}' এর স্টক শেষ")
            return False
        self.cart.add_item(
            product_id=int(product['id']),
            product_name=product['name'],
            unit_price=float(product['sale_price']),
            quantity=1,
        )
        self.update_cart_display()
        self._set_status(f"✅ '{product['name']}' কার্টে যোগ হয়েছে — "
                         "পরের বারকোড স্ক্যান করুন (F2)।")
        return True

    def update_cart_display(self):
        """কার্ট ডিসপ্লে আপডেট করুন"""
        for item in self.cart_tree.get_children():
            self.cart_tree.delete(item)
        
        for item in self.cart.get_items():
            self.cart_tree.insert('', 'end', values=(
                item['product_name'],
                int(item['quantity']),
                format_currency(float(item['unit_price'])),
                format_currency(float(item['total_price']))
            ))
        self.update_total()
    
    def update_total(self):
        """মোট রাশি আপডেট করুন"""
        subtotal = self.cart.get_total()
        try:
            discount = float(self.discount_var.get() or 0)
        except:
            discount = 0
        grand_total = max(0, subtotal - discount)
        
        self.subtotal_label.config(text=format_currency(subtotal))
        self.grand_total_label.config(text=format_currency(grand_total))
        self.paid_var.set(str(grand_total))
        self.calculate_change()
    
    def calculate_change(self):
        """পরিবর্তন হিসাব করুন"""
        try:
            grand_total = float(self.grand_total_label.cget('text').replace('৳ ', '').replace(',', ''))
            paid = float(self.paid_var.get() or 0)
            change = paid - grand_total
            self.change_label.config(text=format_currency(max(0, change)))
        except:
            self.change_label.config(text="৳ 0.00")
    
    def increase_qty(self):
        """পরিমাণ বাড়ান"""
        selection = self.cart_tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "আইটেম নির্বাচন করুন")
            return
        try:
            index = self.cart_tree.index(selection[0])
            item = self.cart.get_items()[index]
            product = self.product_manager.get_product_by_id(int(item['product_id']))
            if item['quantity'] >= product['stock_quantity']:
                messagebox.showwarning("স্টক", "পর্যাপ্ত স্টক নেই")
                return
            self.cart.update_quantity(item['product_id'], item['quantity'] + 1)
            self.update_cart_display()
        except Exception as e:
            messagebox.showerror("ত্রুটি", str(e))
    
    def decrease_qty(self):
        """পরিমাণ কমান"""
        selection = self.cart_tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "আইটেম নির্বাচন করুন")
            return
        try:
            index = self.cart_tree.index(selection[0])
            item = self.cart.get_items()[index]
            if item['quantity'] > 1:
                self.cart.update_quantity(item['product_id'], item['quantity'] - 1)
                self.update_cart_display()
            else:
                messagebox.showwarning("সতর্কতা", "পরিমাণ ন্যূনতম 1")
        except Exception as e:
            messagebox.showerror("ত্রুটি", str(e))
    
    def remove_from_cart(self):
        """কার্ট থেকে মুছুন"""
        selection = self.cart_tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "আইটেম নির্বাচন করুন")
            return
        try:
            index = self.cart_tree.index(selection[0])
            item = self.cart.get_items()[index]
            self.cart.remove_item(item['product_id'])
            self.update_cart_display()
        except Exception as e:
            messagebox.showerror("ত্রুটি", str(e))
    
    def search_customer(self):
        """কাস্টমার খুঁজুন"""
        phone = self.customer_var.get()
        if not phone or phone == "Walk-in Customer":
            return
        try:
            customer = self.customer_manager.get_customer_by_phone(phone)
            if customer:
                self.selected_customer = customer
                self.customer_var.set(f"{customer['name']} - {customer['phone']}")
            else:
                messagebox.showinfo("তথ্য", "কাস্টমার পাওয়া যায়নি")
        except Exception as e:
            messagebox.showerror("ত্রুটি", str(e))
    
    def complete_sale(self):
        """বিক্রয় সম্পূর্ণ করুন"""
        if not self.cart.get_items():
            messagebox.showwarning("কার্ট খালি", "কার্টে পণ্য নেই")
            return
        try:
            discount = float(self.discount_var.get() or 0)
            paid_amount = float(self.paid_var.get() or 0)
            
            total = self.cart.get_total() - discount
            # 'বাকি' (due) বিক্রয়ে আংশিক/শূন্য প্রদান বৈধ — বাকি টাকা
            # sale.create_sale-ই due_amount হিসেবে সংরক্ষণ করে। অন্য
            # পদ্ধতিতে প্রদত্ত পরিমাণ মোটের কম হলে আগের মতোই আটকায়।
            if paid_amount < total and self.payment_method.get() != 'বাকি':
                messagebox.showwarning("পেমেন্ট", "প্রদত্ত পরিমাণ অপর্যাপ্ত")
                return
        except:
            messagebox.showerror("ত্রুটি", "সঠিক পরিমাণ লিখুন")
            return
        
        try:
            customer_id = self.selected_customer['id'] if self.selected_customer else None
            user = self.login_manager.get_current_user()
            # NOTE: 'মোবাইল' must map to 'mobile_banking' — that is the
            # value SaleManager.PAYMENT_METHODS accepts ('mobile' is
            # rejected as অবৈধ পেমেন্ট মাধ্যম). 'বাকি' maps to 'due':
            # a due sale with partial/zero payment completes and the
            # unpaid part is recorded as due_amount by create_sale.
            payment_methods = {'নগদ': 'cash', 'কার্ড': 'card', 'মোবাইল': 'mobile_banking', 'বাকি': 'due', 'চেক': 'cheque'}
            
            result = self.sale_manager.create_sale(
                customer_id=customer_id,
                user_id=user['id'],
                items=self.cart.get_items(),
                discount=discount,
                paid_amount=paid_amount,
                payment_method=payment_methods.get(self.payment_method.get(), 'cash')
            )
            
            if result['success']:
                messagebox.showinfo("সফল", f"বিক্রয় সফল!\nইনভয়েস: {result.get('invoice_no', 'N/A')}")
                self.reset_form()
            else:
                messagebox.showerror("ব্যর্থ", result.get('message', 'বিক্রয় ব্যর্থ'))
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"বিক্রয় প্রক্রিয়া ব্যর্থ: {str(e)}")
    
    def reset_form(self):
        """ফর্ম রিসেট করুন"""
        self.cart.clear()
        self.update_cart_display()
        self.customer_var.set("Walk-in Customer")
        self.selected_customer = None
        self.discount_var.set("0")
        self.paid_var.set("0")
        self.payment_method.set("নগদ")
        self.product_search_var.set("")
        if hasattr(self, 'barcode_var'):
            self.barcode_var.set("")
        self.load_products()
        self._set_status("নতুন বিক্রয়ের জন্য প্রস্তুত — বারকোড স্ক্যান করুন।")
        if hasattr(self, 'barcode_entry'):
            self.barcode_entry.focus_set()
