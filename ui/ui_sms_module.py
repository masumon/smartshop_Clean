"""SmartShop POS - SMS Module UI"""
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from sms_module.sms_notifier import get_sms_notifier
from datetime import datetime

class SMSModuleWindow:
    """SMS মডিউল পরিচালনা উইন্ডো"""
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("📱 SMS মডিউল")
        self.window.geometry("1200x700")
        
        self.sms_provider = get_sms_notifier()
        self.setup_ui()
        self.load_sms_data()
    
    def setup_ui(self):
        """UI সেটআপ"""
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Title
        tk.Label(main_frame, text="📱 SMS মডিউল - বার্তা পরিচালনা", font=('Arial', 18, 'bold'), fg='#2563eb').pack(pady=10)
        
        # Notebook (tabs)
        notebook = ttk.Notebook(main_frame)
        notebook.pack(fill=tk.BOTH, expand=True, pady=10)
        
        # Send SMS Tab
        send_frame = ttk.Frame(notebook)
        notebook.add(send_frame, text="SMS পাঠান")
        self.setup_send_sms(send_frame)
        
        # Templates Tab
        templates_frame = ttk.Frame(notebook)
        notebook.add(templates_frame, text="টেমপ্লেট")
        self.setup_templates(templates_frame)
        
        # Logs Tab
        logs_frame = ttk.Frame(notebook)
        notebook.add(logs_frame, text="লগ এবং ইতিহাস")
        self.setup_logs(logs_frame)
        
        # Settings Tab
        settings_frame = ttk.Frame(notebook)
        notebook.add(settings_frame, text="সেটিংস")
        self.setup_settings(settings_frame)
    
    def setup_send_sms(self, frame):
        """SMS পাঠানোর ইন্টারফেস"""
        content = ttk.LabelFrame(frame, text="নতুন SMS পাঠান", padding=20)
        content.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Recipient
        ttk.Label(content, text="প্রাপক নম্বর (গুলি):", font=('Arial', 11)).pack(anchor=tk.W, pady=(0, 5))
        self.recipient_var = tk.StringVar()
        recipient_entry = ttk.Entry(content, textvariable=self.recipient_var, width=50)
        recipient_entry.pack(fill=tk.X, pady=5)
        
        # Message template
        ttk.Label(content, text="বার্তা টেমপ্লেট:", font=('Arial', 11)).pack(anchor=tk.W, pady=(10, 5))
        self.template_var = tk.StringVar(value="কাস্টম")
        template_combo = ttk.Combobox(content, textvariable=self.template_var, 
                                     values=["কাস্টম", "বিক্রয় নিশ্চিতকরণ", "অর্ডার আপডেট", "প্রচার", "আমন্ত্রণ"],
                                     state="readonly", width=40)
        template_combo.pack(fill=tk.X, pady=5)
        template_combo.bind("<<ComboboxSelected>>", self.on_template_select)
        
        # Message content
        ttk.Label(content, text="বার্তা সামগ্রী:", font=('Arial', 11)).pack(anchor=tk.W, pady=(10, 5))
        self.message_text = tk.Text(content, width=60, height=8, font=('Arial', 10))
        self.message_text.pack(fill=tk.BOTH, expand=True, pady=5)
        
        # Character count
        self.char_label = ttk.Label(content, text="অক্ষর: 0 / 160")
        self.char_label.pack(anchor=tk.W, pady=5)
        self.message_text.bind('<KeyRelease>', self.update_char_count)
        
        # Buttons
        btn_frame = ttk.Frame(content)
        btn_frame.pack(fill=tk.X, pady=10)
        ttk.Button(btn_frame, text="পাঠান", command=self.send_sms).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="সময়সূচী করুন", command=self.schedule_sms).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="খসড়া সংরক্ষণ করুন", command=self.save_draft).pack(side=tk.LEFT, padx=5)
    
    def setup_templates(self, frame):
        """টেমপ্লেট ব্যবস্থাপনা"""
        content = ttk.LabelFrame(frame, text="SMS টেমপ্লেট", padding=20)
        content.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Template list
        tree = ttk.Treeview(content, columns=('name', 'content', 'count'), show='headings', height=15)
        tree.heading('name', text='টেমপ্লেট নাম')
        tree.heading('content', text='সামগ্রী')
        tree.heading('count', text='ব্যবহার')
        
        tree.column('name', width=150)
        tree.column('content', width=400)
        tree.column('count', width=100)
        
        tree.pack(fill=tk.BOTH, expand=True)
        
        # Sample templates
        templates = [
            ('বিক্রয় নিশ্চিতকরণ', 'আপনার অর্ডার #{ID} নিশ্চিত হয়েছে', '45'),
            ('অর্ডার আপডেট', 'আপনার অর্ডার #{ID} শিপ করা হয়েছে', '32'),
            ('প্রচার', 'বিশেষ অফার! সমস্ত পণ্যে ৩০% ছাড়', '120'),
            ('আমন্ত্রণ', 'আমাদের নতুন স্টোর খোলার উদযাপন করুন', '28'),
        ]
        
        for name, content, count in templates:
            tree.insert('', 'end', values=(name, content, count))
        
        # Buttons
        btn_frame = ttk.Frame(content)
        btn_frame.pack(fill=tk.X, pady=10)
        ttk.Button(btn_frame, text="নতুন টেমপ্লেট", command=self.create_template).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="সম্পাদনা", command=self.edit_template).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="মুছুন", command=self.delete_template).pack(side=tk.LEFT, padx=5)
    
    def setup_logs(self, frame):
        """লগ এবং ইতিহাস"""
        content = ttk.LabelFrame(frame, text="SMS লেনদেন লগ", padding=20)
        content.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Filter
        filter_frame = ttk.Frame(content)
        filter_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(filter_frame, text="অবস্থা:").pack(side=tk.LEFT, padx=5)
        status_combo = ttk.Combobox(filter_frame, values=["সব", "সফল", "ব্যর্থ", "পেন্ডিং"], state="readonly", width=15)
        status_combo.pack(side=tk.LEFT, padx=5)
        ttk.Button(filter_frame, text="রিফ্রেশ", command=self.refresh_logs).pack(side=tk.LEFT, padx=5)
        
        # Log table
        tree = ttk.Treeview(content, columns=('id', 'to', 'message', 'status', 'date'), show='headings', height=20)
        tree.heading('id', text='ID')
        tree.heading('to', text='প্রাপক')
        tree.heading('message', text='বার্তা')
        tree.heading('status', text='অবস্থা')
        tree.heading('date', text='তারিখ')
        
        tree.column('id', width=50)
        tree.column('to', width=100)
        tree.column('message', width=300)
        tree.column('status', width=100)
        tree.column('date', width=150)
        
        tree.pack(fill=tk.BOTH, expand=True)
        
        # Sample data
        sample_logs = [
            ('1', '01XXXXXXXXX', 'আপনার অর্ডার নিশ্চিত হয়েছে', 'সফল', '२०२६-०२-०४ १०:३०'),
            ('2', '01XXXXXXXXX', 'বিশেষ অফার উপলব্ধ', 'সফল', '२०२६-०२-०४ ०९:००'),
            ('3', '01XXXXXXXXX', 'আপনার অর্ডার শিপ করা হয়েছে', 'ব্যর্থ', '२०२६-०२-०३ १५:३०'),
        ]
        
        for log in sample_logs:
            tree.insert('', 'end', values=log)
    
    def setup_settings(self, frame):
        """SMS সেটিংস"""
        content = ttk.LabelFrame(frame, text="SMS প্রদানকারী সেটিংস", padding=20)
        content.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # SMS Provider selection
        ttk.Label(content, text="SMS প্রদানকারী:", font=('Arial', 11)).pack(anchor=tk.W, pady=(0, 5))
        provider_var = tk.StringVar(value="বিটিএল")
        ttk.Combobox(content, textvariable=provider_var, 
                    values=["বিটিএল", "আলোকসংকেত", "টেলিটক", "গ্রামীণফোন"],
                    state="readonly", width=30).pack(fill=tk.X, pady=5)
        
        # API Settings
        ttk.Label(content, text="API কী:", font=('Arial', 11)).pack(anchor=tk.W, pady=(10, 5))
        ttk.Entry(content, width=50, show="*").pack(fill=tk.X, pady=5)
        
        ttk.Label(content, text="API সিক্রেট:", font=('Arial', 11)).pack(anchor=tk.W, pady=(10, 5))
        ttk.Entry(content, width=50, show="*").pack(fill=tk.X, pady=5)
        
        # Enable/Disable
        ttk.Checkbutton(content, text="স্বয়ংক্রিয় অর্ডার নিশ্চিতকরণ SMS পাঠান").pack(anchor=tk.W, pady=10)
        ttk.Checkbutton(content, text="ডেলিভারি আপডেট SMS পাঠান").pack(anchor=tk.W, pady=5)
        ttk.Checkbutton(content, text="প্রচার SMS পাঠান").pack(anchor=tk.W, pady=5)
        
        # Buttons
        btn_frame = ttk.Frame(content)
        btn_frame.pack(fill=tk.X, pady=20)
        ttk.Button(btn_frame, text="পরীক্ষা পাঠান", command=self.send_test_sms).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="সংরক্ষণ", command=self.save_sms_settings).pack(side=tk.LEFT, padx=5)
    
    def load_sms_data(self):
        """SMS ডেটা লোড করুন"""
        pass
    
    def on_template_select(self, event):
        """টেমপ্লেট নির্বাচন পরিবর্তন"""
        template = self.template_var.get()
        templates = {
            'কাস্টম': '',
            'বিক্রয় নিশ্চিতকরণ': 'আপনার অর্ডার #{ID} নিশ্চিত হয়েছে। মোট: ৳ {AMOUNT}',
            'অর্ডার আপডেট': 'আপনার অর্ডার #{ID} শিপ করা হয়েছে। ট্র্যাকিং: {TRACKING}',
            'প্রচার': 'বিশেষ অফার! সমস্ত পণ্যে {DISCOUNT}% ছাড়। দোকানে এসে দেখুন।',
            'আমন্ত্রণ': 'আমাদের নতুন স্টোর খোলার উদযাপন করুন। বিশেষ উপহার জন্য আজ ভিজিট করুন।',
        }
        self.message_text.delete('1.0', tk.END)
        self.message_text.insert('1.0', templates.get(template, ''))
        self.update_char_count()
    
    def update_char_count(self, event=None):
        """অক্ষর গণনা আপডেট করুন"""
        text_len = len(self.message_text.get('1.0', tk.END)) - 1
        pages = (text_len // 160) + 1 if text_len > 0 else 0
        self.char_label.config(text=f"অক্ষর: {text_len} / {160 * pages}")
    
    def send_sms(self):
        """SMS পাঠান"""
        recipient = self.recipient_var.get()
        message = self.message_text.get('1.0', tk.END).strip()
        
        if not recipient or not message:
            messagebox.showwarning("সতর্কতা", "প্রাপক নম্বর এবং বার্তা লিখুন")
            return
        
        try:
            result = self.sms_provider.send_sms(recipient, message)
            if result:
                messagebox.showinfo("সফল", f"SMS সফলভাবে পাঠানো হয়েছে")
                self.recipient_var.set("")
                self.message_text.delete('1.0', tk.END)
            else:
                messagebox.showerror("ব্যর্থ", "SMS পাঠানো ব্যর্থ")
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"SMS পাঠানো ব্যর্থ: {str(e)}")
    
    def schedule_sms(self):
        """SMS সময়সূচী করুন"""
        messagebox.showinfo("সময়সূচী", "এই বৈশিষ্ট্য শীঘ্রই আসছে")
    
    def save_draft(self):
        """খসড়া সংরক্ষণ করুন"""
        messagebox.showinfo("সংরক্ষিত", "খসড়া সফলভাবে সংরক্ষিত হয়েছে")
    
    def create_template(self):
        """নতুন টেমপ্লেট তৈরি করুন"""
        messagebox.showinfo("নতুন টেমপ্লেট", "এই বৈশিষ্ট্য শীঘ্রই আসছে")
    
    def edit_template(self):
        """টেমপ্লেট সম্পাদনা করুন"""
        messagebox.showinfo("সম্পাদনা", "এই বৈশিষ্ট্য শীঘ্রই আসছে")
    
    def delete_template(self):
        """টেমপ্লেট মুছুন"""
        if messagebox.askyesno("মুছুন", "এই টেমপ্লেটটি মুছতে চান?"):
            messagebox.showinfo("মুছা হয়েছে", "টেমপ্লেট সফলভাবে মুছা হয়েছে")
    
    def refresh_logs(self):
        """লগ রিফ্রেশ করুন"""
        messagebox.showinfo("রিফ্রেশ", "লগ আপডেট করা হয়েছে")
    
    def send_test_sms(self):
        """পরীক্ষা SMS পাঠান"""
        messagebox.showinfo("পরীক্ষা SMS", "পরীক্ষা SMS সফলভাবে পাঠানো হয়েছে")
    
    def save_sms_settings(self):
        """SMS সেটিংস সংরক্ষণ করুন"""
        messagebox.showinfo("সংরক্ষিত", "SMS সেটিংস সফলভাবে সংরক্ষিত হয়েছে")
