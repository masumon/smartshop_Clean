"""ব্যাকআপ এবং পুনরুদ্ধার উইন্ডো"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime

# --- Step 4 permission gate -------------------------------------------------
# Sensitive windows accept optional current_user/user_data/actor_id so old
# parent-only calls still open the screen, but a sensitive action with no
# known identity is honestly permission-pending/denied, never silently
# allowed. Checks go through auth.permissions defensively (lazy import,
# fail closed on any error).
def _resolve_actor(current_user=None, user_data=None, actor_id=None):
    """Normalize optional actor identity; unknown identity stays unknown."""
    source = current_user if current_user is not None else user_data
    role = permissions = username = None
    if isinstance(source, bool):
        source = None
    if isinstance(source, int):
        if actor_id is None:
            actor_id = source
    elif isinstance(source, dict):
        if actor_id is None:
            actor_id = source.get('id', source.get('user_id'))
        role = source.get('role_name') or source.get('role')
        permissions = source.get('permissions')
        username = source.get('username')
    elif source is not None:
        if actor_id is None:
            actor_id = getattr(source, 'id', getattr(source, 'user_id', None))
        role = getattr(source, 'role_name', None) or getattr(source, 'role', None)
        permissions = getattr(source, 'permissions', None)
        username = getattr(source, 'username', None)
    if role is not None:
        role = str(getattr(role, 'value', role)).strip() or None
    return {'actor_id': actor_id, 'role': role,
            'permissions': permissions, 'username': username}


def _actor_permission(actor, *permissions):
    """(allowed, identity_pending) for any-of `permissions`; fail closed."""
    actor = actor or {}
    if (actor.get('actor_id') is None and not actor.get('role')
            and not actor.get('permissions')):
        return False, True
    for permission in permissions:
        allowed = None
        if actor.get('actor_id') is not None:
            try:
                from auth.permissions import check_permission
                allowed = bool(check_permission(actor['actor_id'], permission))
            except Exception:
                allowed = None  # fall through to role data below
        if allowed is None:
            try:
                from auth.permissions import role_has_permission
                allowed = bool(role_has_permission(
                    actor.get('role'), permission, actor.get('permissions')))
            except Exception:
                allowed = False
        if allowed:
            return True, False
    return False, False


def _require_actor_permission(actor, *permissions):
    """True only when allowed; else show honest pending/denied message."""
    allowed, pending = _actor_permission(actor, *permissions)
    if allowed:
        return True
    needed = ' / '.join(permissions)
    if pending:
        messagebox.showwarning(
            "অনুমতি বাকি / permission pending",
            "অনুমতি বাকি / permission pending — বর্তমান ইউজারের পরিচয় "
            f"পাওয়া যায়নি, তাই এই কাজ করা যাবে না। (প্রয়োজন: {needed})")
    else:
        messagebox.showwarning(
            "অনুমতি নেই / permission denied",
            "অনুমতি নেই / permission denied — এই কাজের অনুমতি আপনার "
            f"নেই। (প্রয়োজন: {needed})")
    return False



class BackupRestoreWindow:
    """ব্যাকআপ এবং পুনরুদ্ধার ম্যানেজমেন্ট উইন্ডো"""
    
    def __init__(self, parent, current_user=None, user_data=None, actor_id=None):
        # Optional actor identity; parent-only calls still open the screen,
        # but backup/restore then show permission pending/denied.
        self.actor = _resolve_actor(current_user, user_data, actor_id)
        self.current_user = current_user if current_user is not None else user_data
        self.actor_id = self.actor['actor_id']
        self.window = tk.Toplevel(parent)
        self.window.title("🔐 ব্যাকআপ এবং পুনরুদ্ধার")
        self.window.geometry("800x600")
        self.window.transient(parent)
        self._backup_paths = {}
        self._scheduler = None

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
        
        import settings as _settings
        self.auto_backup_var = tk.BooleanVar(
            value=bool(getattr(_settings, 'BACKUP_ENABLED', True)))
        ttk.Checkbutton(settings_frame, text="স্বয়ংক্রিয় ব্যাকআপ সক্ষম",
                       variable=self.auto_backup_var,
                       command=self._on_auto_backup_toggle).pack(anchor=tk.W)

        ttk.Label(settings_frame, text="প্রতিদিন ব্যাকআপ করুন (সময়, HH:MM):").pack(anchor=tk.W, pady=(10, 5))
        self.auto_backup_time_entry = ttk.Entry(settings_frame, width=20)
        self.auto_backup_time_entry.insert(
            0, str(getattr(_settings, 'AUTO_BACKUP_TIME', '02:00')))
        self.auto_backup_time_entry.pack(anchor=tk.W)
        self.scheduler_label = ttk.Label(
            settings_frame, text="স্বয়ংক্রিয় ব্যাকআপ: বন্ধ আছে",
            font=('Arial', 10))
        self.scheduler_label.pack(anchor=tk.W, pady=(5, 0))

    def _on_auto_backup_toggle(self):
        """স্বয়ংক্রিয় ব্যাকআপ চালু/বন্ধ — এই সেশনে আসল daemon scheduler।"""
        if not self.auto_backup_var.get():
            if self._scheduler is not None:
                self._scheduler.stop()
                self._scheduler = None
            self.scheduler_label.config(text="স্বয়ংক্রিয় ব্যাকআপ: বন্ধ আছে")
            return
        from backup_module.scheduler import BackupScheduler, parse_daily_time
        when = self.auto_backup_time_entry.get().strip()
        try:
            parse_daily_time(when)
        except (ValueError, AttributeError):
            messagebox.showwarning(
                "ভুল সময়", f"সময় HH:MM আকারে দিন (যেমন 02:00)। পাওয়া গেছে: {when!r}")
            self.auto_backup_var.set(False)
            return
        try:
            from backup_module.backup import BackupManager
            self._scheduler = BackupScheduler(
                manager=BackupManager(), daily_time=when)
            status = self._scheduler.start()
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"স্বয়ংক্রিয় ব্যাকআপ চালু হয়নি: {e}")
            self.auto_backup_var.set(False)
            return
        self.scheduler_label.config(
            text=f"স্বয়ংক্রিয় ব্যাকআপ: চালু — পরের ব্যাকআপ {status.get('next_backup_at')}")

    def load_backups(self):
        """ব্যাকআপ লোড করুন — ডিস্কের আসল ফাইল, যাচাইসহ।"""
        for item in self.backup_tree.get_children():
            self.backup_tree.delete(item)
        self._backup_paths = {}
        try:
            from backup_module.backup import BackupManager
            manager = BackupManager()
            backups = manager.list_backups(verify=True)
            status = manager.get_status()
        except Exception as e:
            self.info_label.config(
                text=f"ব্যাকআপ তালিকা পড়া যায়নি / could not list backups: {e}")
            return
        for backup in backups:
            verified = backup.get('verified')
            status_text = ('ঠিক আছে' if verified is True else
                           'নষ্ট!' if verified is False else 'যাচাই হয়নি')
            item = self.backup_tree.insert('', tk.END, values=(
                backup['name'], backup['created_at'],
                f"{backup['size_bytes'] / 1024:.1f} KB",
                'সেফটি কপি' if backup['type'] == 'safety' else 'ব্যাকআপ',
                status_text))
            self._backup_paths[item] = backup['path']
        last = status.get('last_backup_at') or 'কখনো হয়নি / never'
        if status.get('status') == 'last_failed':
            info = (f"শেষ ব্যাকআপ: {last}\n"
                    f"সর্বশেষ চেষ্টা ব্যর্থ: "
                    f"{status.get('last_failure_reason')}")
        elif status.get('status') == 'never_backed_up':
            info = "এখনো কোনো ব্যাকআপ হয়নি / no backup yet"
        else:
            info = (f"শেষ সফল ব্যাকআপ: {last}\n"
                    f"ফাইল: {status.get('last_backup_file') or ''}\n"
                    f"মোট ব্যাকআপ: {status.get('backup_count')}টি")
        self.info_label.config(text=info)

    def _backup_path_for_name(self, name):
        """backup_logs থেকে নাম মিলিয়ে পুরো ফাইল পথ বের করুন।"""
        import os
        try:
            from backup_module.backup import get_backup_manager
            for b in get_backup_manager().get_backup_list() or []:
                path = (b.get('backup_file') or '') if isinstance(b, dict) else ''
                if os.path.basename(path) == name:
                    return path
        except Exception:
            pass
        return None

    def create_backup(self):
        """নতুন ব্যাকআপ তৈরি করুন — আসল BackupManager দিয়ে।"""
        if not _require_actor_permission(self.actor, 'manage_backup'):
            return
        if messagebox.askyesno("ব্যাকআপ", "এখনই ব্যাকআপ তৈরি করতে চান?"):
            try:
                from backup_module.backup import get_backup_manager
                result = get_backup_manager().create_backup(kind='manual')
            except Exception as e:
                messagebox.showerror("ত্রুটি", f"ব্যাকআপ তৈরি ব্যর্থ: {e}")
                return
            if isinstance(result, dict) and result.get('success'):
                messagebox.showinfo(
                    "সফল",
                    "ব্যাকআপ তৈরি হয়েছে।\n"
                    f"{result.get('backup_file', '')}")
            else:
                message = (result.get('message') if isinstance(result, dict)
                           else None)
                messagebox.showerror(
                    "ব্যর্থ", message or "ব্যাকআপ তৈরি ব্যর্থ")
            self.load_backups()

    def restore_backup(self):
        """ব্যাকআপ পুনরুদ্ধার করুন (DB restore: manage_backup required)।

        নির্বাচিত সারির আসল ফাইল পথ load_backups-এর _backup_paths
        থেকে নেওয়া হয়; না পেলে নাম দিয়ে backup_logs-এ খোঁজা হয়।
        Restore-এর আগে বর্তমান ডাটাবেজের সেফটি কপি নেওয়া হয়।
        """
        if not _require_actor_permission(self.actor, 'manage_backup'):
            return
        selection = self.backup_tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "ব্যাকআপ নির্বাচন করুন")
            return

        backup_name = self.backup_tree.item(selection[0])['values'][0]
        backup_path = self._backup_paths.get(selection[0])
        if not backup_path:
            backup_path = self._backup_path_for_name(backup_name)
        if not backup_path:
            messagebox.showwarning(
                "সংযোগ বাকি",
                "সংযোগ বাকি / pending — এই ব্যাকআপের ফাইল পাওয়া যায়নি।")
            return

        if messagebox.askyesno(
                "নিশ্চিত করুন",
                "'" + backup_name + "' থেকে পুনরুদ্ধার করতে চান?\n\n"
                "বর্তমান ডেটার একটি সেফটি কপি আগে নেওয়া হবে, "
                "তারপর বর্তমান ডেটা এই ব্যাকআপ দিয়ে বদলে যাবে।"):
            try:
                from backup_module.restore import restore_backup
                result = restore_backup(backup_path)
            except Exception as e:
                messagebox.showerror("ত্রুটি", f"পুনরুদ্ধার ব্যর্থ: {e}")
                return
            if isinstance(result, dict) and result.get('success'):
                messagebox.showinfo(
                    "সফল",
                    "ব্যাকআপ পুনরুদ্ধার হয়েছে।\n"
                    "সেফটি কপি: "
                    + str(result.get('safety_backup_file')
                          or 'নেই (ডাটাবেস ছিল না)') + "\n"
                    "পরিবর্তন দেখতে অ্যাপটি পুনরায় চালু করুন।")
            else:
                message = (result.get('message') if isinstance(result, dict)
                           else None)
                messagebox.showerror(
                    "ব্যর্থ",
                    (message or "পুনরুদ্ধার ব্যর্থ")
                    + "\nবর্তমান ডেটা অপরিবর্তিত আছে।")
            self.load_backups()
