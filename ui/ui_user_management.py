"""ইউজার ম্যানেজমেন্ট উইন্ডো"""
import tkinter as tk
from tkinter import ttk, messagebox
from auth.user import get_user_manager
from utils import hash_password


class UserManagementWindow:
    """ইউজার ম্যানেজমেন্ট এবং সম্পাদনা উইন্ডো"""
    
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("ইউজার ম্যানেজমেন্ট")
        self.window.geometry("900x600")
        self.window.state('zoomed')
        
        self.user_manager = get_user_manager()
        self.selected_user = None
        
        self.setup_ui()
        self.load_users()
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # শীর্ষ বার
        top_frame = ttk.Frame(main_frame)
        top_frame.pack(fill=tk.X, pady=10)
        
        ttk.Label(top_frame, text="👤 ইউজার ম্যানেজমেন্ট", font=('Arial', 14, 'bold')).pack(side=tk.LEFT)
        
        ttk.Button(top_frame, text="➕ নতুন ইউজার", command=self.add_new_user).pack(side=tk.RIGHT, padx=5)
        ttk.Button(top_frame, text="🔧 সম্পাদনা", command=self.edit_user).pack(side=tk.RIGHT, padx=5)
        ttk.Button(top_frame, text="🗑️ মুছুন", command=self.delete_user).pack(side=tk.RIGHT, padx=5)
        ttk.Button(top_frame, text="🔄 রিফ্রেশ", command=self.load_users).pack(side=tk.RIGHT, padx=5)
        
        # ইউজার লিস্ট
        list_frame = ttk.LabelFrame(main_frame, text="সমস্ত ইউজার", padding=10)
        list_frame.pack(fill=tk.BOTH, expand=True, pady=10)
        
        columns = ('id', 'username', 'email', 'role', 'status', 'created_at')
        self.user_tree = ttk.Treeview(list_frame, columns=columns, show='headings', height=15)
        
        self.user_tree.heading('id', text='আইডি')
        self.user_tree.heading('username', text='ইউজারনেম')
        self.user_tree.heading('email', text='ইমেইল')
        self.user_tree.heading('role', text='ভূমিকা')
        self.user_tree.heading('status', text='অবস্থা')
        self.user_tree.heading('created_at', text='তৈরি')
        
        self.user_tree.column('id', width=40)
        self.user_tree.column('username', width=120)
        self.user_tree.column('email', width=200)
        self.user_tree.column('role', width=80)
        self.user_tree.column('status', width=80)
        self.user_tree.column('created_at', width=120)
        
        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.user_tree.yview)
        self.user_tree.configure(yscrollcommand=scrollbar.set)
        self.user_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        self.user_tree.bind('<Double-1>', lambda e: self.edit_user())
        
        # তথ্য প্যানেল
        info_frame = ttk.LabelFrame(main_frame, text="ইউজার তথ্য", padding=10)
        info_frame.pack(fill=tk.X, pady=10)
        
        # সংক্ষিপ্ত তথ্য
        self.info_label = ttk.Label(info_frame, text="কোন ইউজার নির্বাচিত নেই", font=('Arial', 10))
        self.info_label.pack(anchor=tk.W)
    
    def load_users(self):
        """সমস্ত ইউজার লোড করুন"""
        for item in self.user_tree.get_children():
            self.user_tree.delete(item)
        
        try:
            users = self.user_manager.get_all_users()
            for user in users:
                status = "সক্রিয়" if user.get('is_active', True) else "নিষ্ক্রিয়"
                self.user_tree.insert('', 'end', values=(
                    user['id'],
                    user.get('username', ''),
                    user.get('email', ''),
                    user.get('role', 'employee'),
                    status,
                    user.get('created_at', '')[:10]
                ))
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"ইউজার লোড ব্যর্থ: {str(e)}")
    
    def add_new_user(self):
        """নতুন ইউজার যোগ করুন"""
        dialog = UserEditDialog(self.window, self.user_manager, is_new=True)
        if dialog.result:
            self.load_users()
            messagebox.showinfo("সফল", "ইউজার যোগ হয়েছে")
    
    def edit_user(self):
        """ইউজার সম্পাদনা করুন"""
        selection = self.user_tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "ইউজার নির্বাচন করুন")
            return
        
        user_id = self.user_tree.item(selection[0])['values'][0]
        try:
            user = self.user_manager.get_user(user_id)
            dialog = UserEditDialog(self.window, self.user_manager, user_data=user)
            if dialog.result:
                self.load_users()
                messagebox.showinfo("সফল", "ইউজার আপডেট হয়েছে")
        except Exception as e:
            messagebox.showerror("ত্রুটি", str(e))
    
    def delete_user(self):
        """ইউজার মুছুন"""
        selection = self.user_tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "ইউজার নির্বাচন করুন")
            return
        
        user_id = self.user_tree.item(selection[0])['values'][0]
        username = self.user_tree.item(selection[0])['values'][1]
        
        if messagebox.askyesno("নিশ্চিত করুন", f"'{username}' মুছতে চান?"):
            try:
                self.user_manager.delete_user(user_id)
                self.load_users()
                messagebox.showinfo("সফল", "ইউজার মুছা হয়েছে")
            except Exception as e:
                messagebox.showerror("ত্রুটি", str(e))


class UserEditDialog:
    """ইউজার সম্পাদনা ডায়ালগ"""
    
    def __init__(self, parent, user_manager, is_new=False, user_data=None):
        self.window = tk.Toplevel(parent)
        self.window.title("নতুন ইউজার" if is_new else "ইউজার সম্পাদনা")
        self.window.geometry("400x500")
        self.window.transient(parent)
        self.window.grab_set()
        
        self.user_manager = user_manager
        self.is_new = is_new
        self.user_data = user_data or {}
        self.result = None
        
        self.setup_ui()
    
    def setup_ui(self):
        main_frame = ttk.Frame(self.window, padding=20)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # ইউজারনেম
        ttk.Label(main_frame, text="ইউজারনেম:", font=('Arial', 10)).pack(anchor=tk.W, pady=(10, 5))
        self.username_var = tk.StringVar(value=self.user_data.get('username', ''))
        username_entry = ttk.Entry(main_frame, textvariable=self.username_var, width=40)
        username_entry.pack(fill=tk.X, pady=(0, 10))
        
        # ইমেইল
        ttk.Label(main_frame, text="ইমেইল:", font=('Arial', 10)).pack(anchor=tk.W, pady=(10, 5))
        self.email_var = tk.StringVar(value=self.user_data.get('email', ''))
        email_entry = ttk.Entry(main_frame, textvariable=self.email_var, width=40)
        email_entry.pack(fill=tk.X, pady=(0, 10))
        
        # ফুল নেম
        ttk.Label(main_frame, text="সম্পূর্ণ নাম:", font=('Arial', 10)).pack(anchor=tk.W, pady=(10, 5))
        self.fullname_var = tk.StringVar(value=self.user_data.get('full_name', ''))
        fullname_entry = ttk.Entry(main_frame, textvariable=self.fullname_var, width=40)
        fullname_entry.pack(fill=tk.X, pady=(0, 10))
        
        # ভূমিকা
        ttk.Label(main_frame, text="ভূমিকা:", font=('Arial', 10)).pack(anchor=tk.W, pady=(10, 5))
        self.role_var = tk.StringVar(value=self.user_data.get('role', 'employee'))
        role_combo = ttk.Combobox(
            main_frame,
            textvariable=self.role_var,
            values=['admin', 'manager', 'salesman', 'employee'],
            state='readonly',
            width=37
        )
        role_combo.pack(fill=tk.X, pady=(0, 10))
        
        # পাসওয়ার্ড
        ttk.Label(main_frame, text="পাসওয়ার্ড:", font=('Arial', 10)).pack(anchor=tk.W, pady=(10, 5))
        self.password_var = tk.StringVar()
        password_entry = ttk.Entry(main_frame, textvariable=self.password_var, show="*", width=40)
        password_entry.pack(fill=tk.X, pady=(0, 10))
        
        if not self.is_new:
            ttk.Label(main_frame, text="(খালি রেখে দিলে পাসওয়ার্ড অপরিবর্তিত থাকবে)", font=('Arial', 8)).pack(anchor=tk.W)
        
        # অবস্থা
        self.active_var = tk.BooleanVar(value=self.user_data.get('is_active', True))
        active_check = ttk.Checkbutton(main_frame, text="সক্রিয়", variable=self.active_var)
        active_check.pack(anchor=tk.W, pady=10)
        
        # বোতাম
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=20)
        
        ttk.Button(btn_frame, text="সংরক্ষণ", command=self.save).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="বাতিল", command=self.window.destroy).pack(side=tk.LEFT, padx=5)
    
    def save(self):
        """পরিবর্তন সংরক্ষণ করুন"""
        username = self.username_var.get().strip()
        email = self.email_var.get().strip()
        fullname = self.fullname_var.get().strip()
        role = self.role_var.get()
        password = self.password_var.get()
        
        if not username:
            messagebox.showwarning("সতর্কতা", "ইউজারনেম প্রয়োজন")
            return
        
        if not email:
            messagebox.showwarning("সতর্কতা", "ইমেইল প্রয়োজন")
            return
        
        if self.is_new and not password:
            messagebox.showwarning("সতর্কতা", "পাসওয়ার্ড প্রয়োজন")
            return
        
        try:
            if self.is_new:
                result = self.user_manager.create_user(
                    username=username,
                    email=email,
                    password=password,
                    full_name=fullname,
                    role=role
                )
            else:
                if password:
                    self.user_data['password'] = hash_password(password)
                
                self.user_data['username'] = username
                self.user_data['email'] = email
                self.user_data['full_name'] = fullname
                self.user_data['role'] = role
                self.user_data['is_active'] = self.active_var.get()
                
                result = self.user_manager.update_user(self.user_data['id'], self.user_data)
            
            if result:
                self.result = True
                self.window.destroy()
            else:
                messagebox.showerror("ত্রুটি", "সংরক্ষণ ব্যর্থ")
        except Exception as e:
            messagebox.showerror("ত্রুটি", str(e))
