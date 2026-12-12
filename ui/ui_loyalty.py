"""SmartShop POS - Loyalty Module UI"""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from loyalty_module.loyalty import get_loyalty_manager
from customer.customer import get_customer_manager
from datetime import datetime

class LoyaltyWindow:
    """লয়্যালটি প্রোগ্রাম ম্যানেজমেন্ট উইন্ডো"""
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("🎁 লয়্যালটি প্রোগ্রাম")
        self.window.geometry("1300x750")
        
        # Defensive: a missing DB/manager shows pending, never fake data.
        try:
            self.loyalty_manager = get_loyalty_manager()
        except Exception:
            self.loyalty_manager = None
        try:
            self.customer_manager = get_customer_manager()
        except Exception:
            self.customer_manager = None
        self.kpi_labels = {}
        self.member_tree = None
        self.search_var = None
        self.status_label = None
        self.setup_ui()
        self.load_loyalty_data()
    
    def setup_ui(self):
        """UI সেটআপ"""
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Title
        tk.Label(main_frame, text="🎁 লয়্যালটি প্রোগ্রাম", font=('Arial', 18, 'bold'), fg='#10b981').pack(pady=10)
        self.status_label = tk.Label(main_frame, text="", font=('Arial', 10), fg='#666')
        self.status_label.pack()
        
        # Notebook
        notebook = ttk.Notebook(main_frame)
        notebook.pack(fill=tk.BOTH, expand=True, pady=10)
        
        # Overview Tab
        overview_frame = ttk.Frame(notebook)
        notebook.add(overview_frame, text="সারসংক্ষেপ")
        self.setup_overview(overview_frame)
        
        # Member List Tab
        members_frame = ttk.Frame(notebook)
        notebook.add(members_frame, text="সদস্য তালিকা")
        self.setup_members(members_frame)
        
        # Rewards Tab
        rewards_frame = ttk.Frame(notebook)
        notebook.add(rewards_frame, text="পুরস্কার")
        self.setup_rewards(rewards_frame)
    
    def setup_overview(self, frame):
        """সারসংক্ষেপ ট্যাব"""
        # Statistics
        stats_frame = ttk.LabelFrame(frame, text="পরিসংখ্যান", padding=10)
        stats_frame.pack(fill=tk.X, padx=10, pady=10)
        
        # KPI Cards — real values load in load_loyalty_data(); "—" until
        # then / when unavailable, never a hardcoded ০ presented as data.
        kpi_data = [
            ("মোট সদস্য", "—"),
            ("সক্রিয় সদস্য", "—"),
            ("মোট পয়েন্ট বিতরণ", "—"),
            ("রিডিম করা পয়েন্ট", "—"),
        ]

        for i, (label, value) in enumerate(kpi_data):
            card = ttk.Frame(stats_frame, relief=tk.FLAT, padding=10)
            card.grid(row=0, column=i, sticky="nsew", padx=5)

            tk.Label(card, text=label, font=('Arial', 10), fg='#666').pack()
            value_label = tk.Label(card, text=value, font=('Arial', 14, 'bold'), fg='#10b981')
            value_label.pack(pady=(5, 0))
            self.kpi_labels[label] = value_label

            stats_frame.grid_columnconfigure(i, weight=1)
        
        # Tier Information
        tier_frame = ttk.LabelFrame(frame, text="লয়্যালটি স্তর", padding=10)
        tier_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        tiers = [
            ("🥉 ব্রোঞ্জ", "০-৫০০ পয়েন্ট", "৫% ছাড়"),
            ("🥈 রূপা", "৫০১-১০০০ পয়েন্ট", "১০% ছাড়"),
            ("🥇 সোনা", "১০০১-২০০০ পয়েন্ট", "১৫% ছাড়"),
            ("💎 প্ল্যাটিনাম", "২০০০+ পয়েন্ট", "২০% ছাড়"),
        ]
        
        columns = ('স্তর', 'পয়েন্ট পরিসীমা', 'সুবিধা')
        tree = ttk.Treeview(tier_frame, columns=columns, show='headings', height=6)
        
        tree.column('স্তর', width=200)
        tree.column('পয়েন্ট পরিসীমা', width=300)
        tree.column('সুবিধা', width=200)
        
        tree.heading('স্তর', text='স্তর')
        tree.heading('পয়েন্ট পরিসীমা', text='পয়েন্ট পরিসীমা')
        tree.heading('সুবিধা', text='সুবিধা')
        
        for tier, points, benefit in tiers:
            tree.insert('', 'end', values=(tier, points, benefit))
        
        tree.pack(fill=tk.BOTH, expand=True)
    
    def setup_members(self, frame):
        """সদস্য তালিকা ট্যাব"""
        # Button frame
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, padx=10, pady=10)
        
        ttk.Button(btn_frame, text="+ নতুন সদস্য", command=self.add_member).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="পয়েন্ট যোগ করুন", command=self.add_points).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="পয়েন্ট রিডিম করুন", command=self.redeem_points).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="রিফ্রেশ", command=self.load_loyalty_data).pack(side=tk.LEFT, padx=5)
        
        # Search frame
        search_frame = ttk.Frame(frame)
        search_frame.pack(fill=tk.X, padx=10, pady=5)
        
        ttk.Label(search_frame, text="খুঁজুন:").pack(side=tk.LEFT, padx=5)
        self.search_var = tk.StringVar()
        search_entry = ttk.Entry(search_frame, textvariable=self.search_var)
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        search_entry.bind('<Return>', lambda e: self.search_members())
        ttk.Button(search_frame, text="অনুসন্ধান", command=self.search_members).pack(side=tk.LEFT, padx=5)
        
        # Member table
        table_frame = ttk.Frame(frame)
        table_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        columns = ('নাম', 'ফোন', 'স্তর', 'পয়েন্ট', 'যোগদানের তারিখ')
        tree = ttk.Treeview(table_frame, columns=columns, show='headings', height=20)
        
        tree.column('নাম', width=150)
        tree.column('ফোন', width=120)
        tree.column('স্তর', width=100)
        tree.column('পয়েন্ট', width=100)
        tree.column('যোগদানের তারিখ', width=150)
        
        tree.heading('নাম', text='নাম')
        tree.heading('ফোন', text='ফোন')
        tree.heading('স্তর', text='স্তর')
        tree.heading('পয়েন্ট', text='পয়েন্ট')
        tree.heading('যোগদানের তারিখ', text='যোগদানের তারিখ')
        
        # No sample members: real rows load in load_loyalty_data()
        self.member_tree = tree

        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscroll=scrollbar.set)
        
        tree.grid(row=0, column=0, sticky='nsew')
        scrollbar.grid(row=0, column=1, sticky='ns')
        
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)
    
    def setup_rewards(self, frame):
        """পুরস্কার ট্যাব"""
        # Reward setup frame
        setup_frame = ttk.LabelFrame(frame, text="পুরস্কার সেটআপ", padding=10)
        setup_frame.pack(fill=tk.X, padx=10, pady=10)
        
        ttk.Label(setup_frame, text="প্রতি ১ টাকায় পয়েন্ট:").pack(anchor=tk.W, pady=5)
        self.points_per_taka_var = tk.StringVar()
        ttk.Spinbox(setup_frame, from_=0.1, to=10, width=10,
                    textvariable=self.points_per_taka_var).pack(anchor=tk.W, padx=20, pady=5)

        ttk.Label(setup_frame, text="বোনাস পয়েন্ট (জন্মদিন):").pack(anchor=tk.W, pady=5)
        self.birthday_bonus_var = tk.StringVar()
        ttk.Spinbox(setup_frame, from_=0, to=1000, width=10,
                    textvariable=self.birthday_bonus_var).pack(anchor=tk.W, padx=20, pady=5)

        ttk.Button(setup_frame, text="সংরক্ষণ করুন",
                   command=self.save_reward_setup).pack(anchor=tk.W, padx=20, pady=10)
        
        # Redemption rules
        rules_frame = ttk.LabelFrame(frame, text="রিডেম্পশন নিয়ম", padding=10)
        rules_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        columns = ('পয়েন্ট', 'পুরস্কার', 'বৈধতা')
        tree = ttk.Treeview(rules_frame, columns=columns, show='headings', height=10)
        
        tree.column('পয়েন্ট', width=150)
        tree.column('পুরস্কার', width=300)
        tree.column('বৈধতা', width=150)
        
        tree.heading('পয়েন্ট', text='পয়েন্ট')
        tree.heading('পুরস্কার', text='পুরস্কার')
        tree.heading('বৈধতা', text='বৈধতা')
        
        rewards = [
            ("১০০", "৳৫০ ছাড়", "৬ মাস"),
            ("২৫০", "৳১৫০ ছাড়", "১ বছর"),
            ("৫০০", "৳৪০০ ছাড়", "১ বছর"),
            ("১০০০", "বিনামূল্যে ডেলিভারি", "৩ মাস"),
        ]
        
        for points, reward, validity in rewards:
            tree.insert('', 'end', values=(points, reward, validity))
        
        tree.pack(fill=tk.BOTH, expand=True)
    
    # --- Data helpers -------------------------------------------------
    def _set_status(self, text):
        if self.status_label is not None:
            self.status_label.config(text=text)

    def _db(self):
        for manager in (self.loyalty_manager, self.customer_manager):
            db = getattr(manager, 'db', None)
            if db is not None:
                return db
        try:
            from db import get_db
            return get_db()
        except Exception:
            return None

    def _safe_scalar(self, sql):
        """One real DB value; None if the table/query is unavailable."""
        try:
            db = self._db()
            fetch_one = getattr(db, 'fetch_one', None)
            if not callable(fetch_one):
                return None
            row = fetch_one(sql)
            if not row:
                return None
            values = list(dict(row).values()) if isinstance(row, dict) \
                else list(row)
            return values[0] if values else None
        except Exception:
            return None

    @staticmethod
    def _tier_for_points(points):
        """Tier name from the ranges already shown in the overview tab."""
        try:
            points = int(points or 0)
        except (TypeError, ValueError):
            points = 0
        if points > 2000:
            return "💎 প্ল্যাটিনাম"
        if points > 1000:
            return "🥇 সোনা"
        if points > 500:
            return "🥈 রূপা"
        return "🥉 ব্রোঞ্জ"

    def _populate_members(self, rows):
        if self.member_tree is None:
            return
        for item in self.member_tree.get_children():
            self.member_tree.delete(item)
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            points = row.get('loyalty_points')
            joined = str(row.get('created_at') or '—')[:10]
            self.member_tree.insert(
                '', 'end',
                iid=str(row['id']) if row.get('id') is not None else '',
                values=(row.get('name') or '—', row.get('phone') or '—',
                        self._tier_for_points(points),
                        '—' if points is None else points, joined))

    def _update_kpis(self):
        # Members/active come from customers (the table the loyalty
        # manager actually uses); distributed/redeemed need the
        # loyalty_transactions ledger — "—" if it does not exist yet.
        values = {
            "মোট সদস্য": self._safe_scalar(
                "SELECT COUNT(*) FROM customers WHERE is_active = 1"),
            "সক্রিয় সদস্য": self._safe_scalar(
                "SELECT COUNT(*) FROM customers "
                "WHERE is_active = 1 AND loyalty_points > 0"),
            "মোট পয়েন্ট বিতরণ": self._safe_scalar(
                "SELECT COALESCE(SUM(points), 0) FROM loyalty_transactions "
                "WHERE transaction_type = 'earn'"),
            "রিডিম করা পয়েন্ট": self._safe_scalar(
                "SELECT COALESCE(SUM(points), 0) FROM loyalty_transactions "
                "WHERE transaction_type = 'redeem'"),
        }
        for label, value in values.items():
            widget = self.kpi_labels.get(label)
            if widget is not None:
                widget.config(text='—' if value is None else str(value))
        return values

    def load_loyalty_data(self):
        """লয়্যালটি ডেটা লোড করুন — real rows/KPIs or honest pending."""
        rows = None
        get_all = getattr(self.customer_manager, 'get_all_customers', None)
        if callable(get_all):
            try:
                rows = get_all()
            except Exception:
                rows = None
        kpi_values = self._update_kpis()
        if rows is None:
            self._populate_members([])
            self._set_status(
                "সংযোগ বাকি / pending — সদস্যের তথ্য পাওয়া যায়নি, "
                "ভুয়া তথ্য দেখানো হচ্ছে না।")
            return False
        self._populate_members(rows)
        if None in kpi_values.values():
            self._set_status(
                "কিছু পরিসংখ্যান সংযোগ বাকি / pending — "
                "যেখানে তথ্য নেই সেখানে — দেখানো হচ্ছে।")
        else:
            self._set_status("")
        return True

    # --- Button actions (existing loyalty/customer APIs) --------------
    def _pending(self, what):
        messagebox.showinfo(
            what,
            "সংযোগ বাকি / pending — এই কাজের সার্ভিস এখনো সংযুক্ত হয়নি।\n"
            "কোনো ভুয়া সফল বার্তা দেখানো হচ্ছে না।")
        return False

    def add_member(self):
        """+ নতুন সদস্য — via CustomerManager.add_customer."""
        add = getattr(self.customer_manager, 'add_customer', None)
        if not callable(add):
            return self._pending("নতুন সদস্য")
        name = simpledialog.askstring(
            "নতুন সদস্য", "সদস্যের নাম:", parent=self.window)
        if not name:
            return False
        phone = simpledialog.askstring(
            "নতুন সদস্য", "ফোন নম্বর:", parent=self.window)
        if not phone:
            return False
        try:
            result = add(name.strip(), phone.strip())
        except Exception:
            messagebox.showerror("ত্রুটি", "সদস্য যোগ করা যায়নি।")
            return False
        if isinstance(result, dict) and result.get('success'):
            messagebox.showinfo("নতুন সদস্য", "সদস্য যোগ হয়েছে।")
            self.load_loyalty_data()
            return True
        message = result.get('message') if isinstance(result, dict) else None
        messagebox.showerror("ত্রুটি", message or "সদস্য যোগ করা যায়নি।")
        return False

    def _selected_customer_id(self):
        if self.member_tree is None:
            return None
        selection = self.member_tree.selection()
        if not selection:
            messagebox.showinfo(
                "সদস্য বাছুন", "আগে তালিকা থেকে একজন সদস্য বাছুন।")
            return None
        try:
            return int(selection[0])
        except (TypeError, ValueError):
            messagebox.showinfo(
                "সদস্য বাছুন", "আগে তালিকা থেকে একজন সদস্য বাছুন।")
            return None

    def _change_points(self, action, title):
        customer_id = self._selected_customer_id()
        if customer_id is None:
            return False
        method = getattr(self.loyalty_manager, action, None)
        if not callable(method):
            return self._pending(title)
        points = simpledialog.askinteger(
            title, "পয়েন্টের সংখ্যা:", parent=self.window, minvalue=1)
        if not points:
            return False
        try:
            result = method(customer_id, points)
        except Exception:
            messagebox.showerror(
                "ত্রুটি",
                "পয়েন্টের কাজটি সম্পন্ন হয়নি — আবার চেষ্টা করুন।")
            self.load_loyalty_data()
            return False
        if isinstance(result, dict) and result.get('success'):
            messagebox.showinfo(
                title, f"হয়ে গেছে। বর্তমান পয়েন্ট: {result.get('points', '—')}")
            self.load_loyalty_data()
            return True
        message = result.get('message') if isinstance(result, dict) else None
        messagebox.showerror("ত্রুটি", message or "পয়েন্টের কাজটি হয়নি।")
        return False

    def add_points(self):
        """পয়েন্ট যোগ করুন — via LoyaltyManager.add_points."""
        return self._change_points('add_points', "পয়েন্ট যোগ করুন")

    def redeem_points(self):
        """পয়েন্ট রিডিম করুন — via LoyaltyManager.redeem_points."""
        return self._change_points('redeem_points', "পয়েন্ট রিডিম করুন")

    def search_members(self):
        """অনুসন্ধান — via CustomerManager.search_customers."""
        term = (self.search_var.get() if self.search_var else '').strip()
        if not term:
            return self.load_loyalty_data()
        search = getattr(self.customer_manager, 'search_customers', None)
        if not callable(search):
            return self._pending("অনুসন্ধান")
        try:
            rows = search(term)
        except Exception:
            rows = None
        if rows is None:
            self._set_status(
                "সংযোগ বাকি / pending — অনুসন্ধানের তথ্য পাওয়া যায়নি।")
            return False
        self._populate_members(rows)
        self._set_status(
            "" if rows else "কোনো সদস্য পাওয়া যায়নি।")
        return True

    def save_reward_setup(self):
        """সংরক্ষণ করুন — no persistence API exists for these two values
        in the loyalty module, so say pending instead of faking a save."""
        return self._pending("পুরস্কার সেটআপ")
