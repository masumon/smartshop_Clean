"""ক্লাউড সিঙ্ক ম্যানেজমেন্ট উইন্ডো"""
import tkinter as tk
from tkinter import ttk, messagebox


class CloudSyncWindow:
    """ক্লাউড সিঙ্ক কনফিগারেশন এবং পরিচালনা উইন্ডো"""
    
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("☁️ ক্লাউড সিঙ্ক")
        self.window.geometry("700x500")
        self.window.transient(parent)
        
        self.setup_ui()
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        ttk.Label(main_frame, text="☁️ ক্লাউড সিঙ্ক সেটিংস", font=('Arial', 14, 'bold')).pack(pady=20)
        
        # সংযোগ অবস্থা
        status_frame = ttk.LabelFrame(main_frame, text="সংযোগ অবস্থা", padding=10)
        status_frame.pack(fill=tk.X, pady=10)
        
        ttk.Label(status_frame, text="☁️ অবস্থা: অনলাইন", font=('Arial', 11, 'bold'), 
                 foreground='green').pack(anchor=tk.W, pady=5)
        ttk.Label(status_frame, text="📡 সেবা: AWS S3 Compatible").pack(anchor=tk.W)
        ttk.Label(status_frame, text="🔐 সুরক্ষা: SSL/TLS এনক্রিপশন").pack(anchor=tk.W)
        
        # কনফিগারেশন
        config_frame = ttk.LabelFrame(main_frame, text="কনফিগারেশন", padding=10)
        config_frame.pack(fill=tk.X, pady=10)
        
        ttk.Label(config_frame, text="এন্ডপয়েন্ট:").pack(anchor=tk.W)
        ttk.Entry(config_frame, width=60).pack(fill=tk.X, pady=5)
        
        ttk.Label(config_frame, text="এক্সেস কী:").pack(anchor=tk.W)
        ttk.Entry(config_frame, show="*", width=60).pack(fill=tk.X, pady=5)
        
        ttk.Label(config_frame, text="গোপন কী:").pack(anchor=tk.W)
        ttk.Entry(config_frame, show="*", width=60).pack(fill=tk.X, pady=5)
        
        # সিঙ্ক অপশন
        sync_frame = ttk.LabelFrame(main_frame, text="সিঙ্ক অপশন", padding=10)
        sync_frame.pack(fill=tk.X, pady=10)
        
        auto_sync_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(sync_frame, text="স্বয়ংক্রিয় সিঙ্ক সক্ষম করুন", 
                       variable=auto_sync_var).pack(anchor=tk.W)
        
        ttk.Label(sync_frame, text="সিঙ্ক ইন্টারভাল (মিনিট):").pack(anchor=tk.W, pady=(10, 5))
        ttk.Spinbox(sync_frame, from_=5, to=60, width=10).pack(anchor=tk.W)
        
        # বোতাম
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=20)
        
        ttk.Button(btn_frame, text="🔄 এখনই সিঙ্ক করুন", 
                  command=lambda: messagebox.showinfo("সিঙ্ক", "সিঙ্ক প্রক্রিয়া শুরু হয়েছে")).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="💾 সংরক্ষণ", 
                  command=lambda: messagebox.showinfo("সফল", "সেটিংস সংরক্ষিত হয়েছে")).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বন্ধ করুন", 
                  command=self.window.destroy).pack(side=tk.RIGHT, padx=5)
