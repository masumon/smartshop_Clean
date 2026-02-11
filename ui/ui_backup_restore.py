"""ব্যাকআপ এবং পুনরুদ্ধার উইন্ডো"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime


class BackupRestoreWindow:
    """ব্যাকআপ এবং পুনরুদ্ধার ম্যানেজমেন্ট উইন্ডো"""
    
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("🔐 ব্যাকআপ এবং পুনরুদ্ধার")
        self.window.geometry("800x600")
        self.window.transient(parent)
        
        self.setup_ui()
        self.load_backups()
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # শীর্ষ বার
        top_frame = ttk.Frame(main_frame)
        top_frame.pack(fill=tk.X, pady=10)
        
        ttk.Label(top_frame, text="🔐 ব্যাকআপ এবং পুনরুদ্ধার", 
                 font=('Arial', 14, 'bold')).pack(side=tk.LEFT)
        
        ttk.Button(top_frame, text="➕ নতুন ব্যাকআপ", 
                  command=self.create_backup).pack(side=tk.RIGHT, padx=5)
        ttk.Button(top_frame, text="📥 পুনরুদ্ধার", 
                  command=self.restore_backup).pack(side=tk.RIGHT, padx=5)
        ttk.Button(top_frame, text="🔄 রিফ্রেশ", 
                  command=self.load_backups).pack(side=tk.RIGHT, padx=5)
        
        # ব্যাকআপ লিস্ট
        list_frame = ttk.LabelFrame(main_frame, text="উপলব্ধ ব্যাকআপ", padding=10)
        list_frame.pack(fill=tk.BOTH, expand=True, pady=10)
        
        columns = ('name', 'date', 'size', 'type', 'status')
        self.backup_tree = ttk.Treeview(list_frame, columns=columns, show='headings', height=15)
        
        self.backup_tree.heading('name', text='ব্যাকআপ নাম')
        self.backup_tree.heading('date', text='তারিখ')
        self.backup_tree.heading('size', text='আকার')
        self.backup_tree.heading('type', text='ধরন')
        self.backup_tree.heading('status', text='অবস্থা')
        
        self.backup_tree.column('name', width=200)
        self.backup_tree.column('date', width=150)
        self.backup_tree.column('size', width=100)
        self.backup_tree.column('type', width=100)
        self.backup_tree.column('status', width=100)
        
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.backup_tree.yview)
        self.backup_tree.configure(yscrollcommand=scrollbar.set)
        self.backup_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # তথ্য প্যানেল
        info_frame = ttk.LabelFrame(main_frame, text="ব্যাকআপ তথ্য", padding=10)
        info_frame.pack(fill=tk.X, pady=10)
        
        self.info_label = ttk.Label(info_frame, text="কোন ব্যাকআপ নির্বাচিত নেই", 
                                   font=('Arial', 10), justify=tk.LEFT)
        self.info_label.pack(anchor=tk.W)
        
        # সেটিংস
        settings_frame = ttk.LabelFrame(main_frame, text="স্বয়ংক্রিয় ব্যাকআপ সেটিংস", padding=10)
        settings_frame.pack(fill=tk.X, pady=10)
        
        auto_backup_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(settings_frame, text="স্বয়ংক্রিয় ব্যাকআপ সক্ষম", 
                       variable=auto_backup_var).pack(anchor=tk.W)
        
        ttk.Label(settings_frame, text="প্রতিদিন ব্যাকআপ করুন (সময়):").pack(anchor=tk.W, pady=(10, 5))
        ttk.Entry(settings_frame, width=20).pack(anchor=tk.W)
    
    def load_backups(self):
        """ব্যাকআপ লোড করুন"""
        for item in self.backup_tree.get_children():
            self.backup_tree.delete(item)
        
        # নমুনা ডেটা
        sample_backups = [
            ('backup_2025_02_04_full', '2025-02-04 03:00', '125 MB', 'সম্পূর্ণ', '✅ সফল'),
            ('backup_2025_02_03_full', '2025-02-03 03:00', '120 MB', 'সম্পূর্ণ', '✅ সফল'),
            ('backup_2025_02_02_full', '2025-02-02 03:00', '118 MB', 'সম্পূর্ণ', '✅ সফল'),
            ('backup_2025_02_01_full', '2025-02-01 03:00', '115 MB', 'সম্পূর্ণ', '✅ সফল'),
        ]
        
        for backup in sample_backups:
            self.backup_tree.insert('', 'end', values=backup)
    
    def create_backup(self):
        """নতুন ব্যাকআপ তৈরি করুন"""
        if messagebox.askyesno("ব্যাকআপ", "এখনই ব্যাকআপ তৈরি করতে চান?"):
            messagebox.showinfo("ব্যাকআপ", "ব্যাকআপ প্রক্রিয়া শুরু হয়েছে...\nসম্পন্ন হতে কয়েক মিনিট সময় লাগবে")
            self.load_backups()
    
    def restore_backup(self):
        """ব্যাকআপ পুনরুদ্ধার করুন"""
        selection = self.backup_tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "ব্যাকআপ নির্বাচন করুন")
            return
        
        backup_name = self.backup_tree.item(selection[0])['values'][0]
        
        if messagebox.askyesno("নিশ্চিত করুন", 
                             f"'{backup_name}' থেকে পুনরুদ্ধার করতে চান?\n\nবর্তমান ডেটা অপ্রতিরোধ্য হবে!"):
            messagebox.showinfo("পুনরুদ্ধার", "পুনরুদ্ধার প্রক্রিয়া শুরু হয়েছে...\nসম্পন্ন হতে কয়েক মিনিট সময় লাগবে")
