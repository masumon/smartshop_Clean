"""SmartShop POS - Loyalty Module UI"""
import tkinter as tk
from tkinter import ttk, messagebox
from loyalty_module.loyalty import get_loyalty_manager
from customer.customer import get_customer_manager
from datetime import datetime

class LoyaltyWindow:
    """লয়্যালটি প্রোগ্রাম ম্যানেজমেন্ট উইন্ডো"""
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("🎁 লয়্যালটি প্রোগ্রাম")
        self.window.geometry("1300x750")
        
        self.loyalty_manager = get_loyalty_manager()
        self.customer_manager = get_customer_manager()
        self.setup_ui()
        self.load_loyalty_data()
    
    def setup_ui(self):
        """UI সেটআপ"""
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Title
        tk.Label(main_frame, text="🎁 লয়্যালটি প্রোগ্রাম", font=('Arial', 18, 'bold'), fg='#10b981').pack(pady=10)
        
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
        
        # KPI Cards
        kpi_data = [
            ("মোট সদস্য", "২৩৫"),
            ("সক্রিয় সদস্য", "১৮৭"),
            ("মোট পয়েন্ট বিতরণ", "৪৫,৬৭০"),
            ("রিডিম করা পয়েন্ট", "১২,৪৫০"),
        ]
        
        for i, (label, value) in enumerate(kpi_data):
            card = ttk.Frame(stats_frame, relief=tk.FLAT, padding=10)
            card.grid(row=0, column=i, sticky="nsew", padx=5)
            
            tk.Label(card, text=label, font=('Arial', 10), fg='#666').pack()
            tk.Label(card, text=value, font=('Arial', 14, 'bold'), fg='#10b981').pack(pady=(5, 0))
            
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
        
        ttk.Button(btn_frame, text="+ নতুন সদস্য").pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="পয়েন্ট যোগ করুন").pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="পয়েন্ট রিডিম করুন").pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="রিফ্রেশ").pack(side=tk.LEFT, padx=5)
        
        # Search frame
        search_frame = ttk.Frame(frame)
        search_frame.pack(fill=tk.X, padx=10, pady=5)
        
        ttk.Label(search_frame, text="খুঁজুন:").pack(side=tk.LEFT, padx=5)
        search_var = tk.StringVar()
        ttk.Entry(search_frame, textvariable=search_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        ttk.Button(search_frame, text="অনুসন্ধান").pack(side=tk.LEFT, padx=5)
        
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
        
        # Sample data
        sample_data = [
            ("রহিম আহমেদ", "01712345678", "🥇 সোনা", "১২০০", "২০২৩-০১-১৫"),
            ("ফাতিমা বেগম", "01812345678", "🥈 রূপা", "৮৫০", "২০২৩-০২-২০"),
            ("আলী হোসেন", "01912345678", "💎 প্ল্যাটিনাম", "২৪০০", "২০২২-১২-০৫"),
            ("সালমা আক্তার", "01712345679", "🥉 ব্রোঞ্জ", "৩৫০", "২০২৩-১০-১০"),
            ("করিম খান", "01812345679", "🥇 সোনা", "১৫০০", "২০২৩-০৩-০১"),
        ]
        
        for row in sample_data:
            tree.insert('', 'end', values=row)
        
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
        ttk.Spinbox(setup_frame, from_=0.1, to=10, width=10).pack(anchor=tk.W, padx=20, pady=5)
        
        ttk.Label(setup_frame, text="বোনাস পয়েন্ট (জন্মদিন):").pack(anchor=tk.W, pady=5)
        ttk.Spinbox(setup_frame, from_=0, to=1000, width=10).pack(anchor=tk.W, padx=20, pady=5)
        
        ttk.Button(setup_frame, text="সংরক্ষণ করুন").pack(anchor=tk.W, padx=20, pady=10)
        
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
            ("১০০", "₹৫০ ছাড়", "৬ মাস"),
            ("২৫০", "₹১৫০ ছাড়", "১ বছর"),
            ("৫০০", "₹৪০০ ছাড়", "১ বছর"),
            ("১০০০", "বিনামূল্যে ডেলিভারি", "৩ মাস"),
        ]
        
        for points, reward, validity in rewards:
            tree.insert('', 'end', values=(points, reward, validity))
        
        tree.pack(fill=tk.BOTH, expand=True)
    
    def load_loyalty_data(self):
        """লয়্যালটি ডেটা লোড করুন"""
        try:
            # Load data from loyalty manager
            pass
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"ডেটা লোড করতে ব্যর্থ: {str(e)}")
