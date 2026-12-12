"""ইউজার ম্যানেজমেন্ট উইন্ডো"""
import inspect
import tkinter as tk
from tkinter import ttk, messagebox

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


def _call_with_actor(func, *args, actor=None, **kwargs):
    """Pass actor_id/actor_username only where the auth API supports them."""
    actor = actor or {}
    try:
        params = inspect.signature(func).parameters
    except (TypeError, ValueError):
        params = {}
    accepts_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD
                         for p in params.values())
    if actor.get('actor_id') is not None and ('actor_id' in params or accepts_kwargs):
        kwargs.setdefault('actor_id', actor['actor_id'])
    if actor.get('username') and ('actor_username' in params or accepts_kwargs):
        kwargs.setdefault('actor_username', actor['username'])
    return func(*args, **kwargs)


try:  # defensive: parallel auth changes must not break this screen import
    from auth.user import get_user_manager
except Exception:
    get_user_manager = None

# Existing role choices kept as fallback when the roles API has no rows
FALLBACK_ROLES = ['admin', 'manager', 'salesman', 'employee']


def _as_dict(row):
    """Normalize dict / sqlite3.Row / object rows; never keep passwords."""
    if row is None:
        return {}
    try:
        data = dict(row)
    except Exception:
        data = {k: getattr(row, k, None) for k in
                ('id', 'username', 'email', 'full_name', 'role', 'role_name',
                 'role_id', 'is_active', 'created_at', 'phone')}
    for secret in ('password', 'password_hash', 'hashed_password'):
        data.pop(secret, None)
    return data


def _result_ok(result):
    if isinstance(result, dict):
        return bool(result.get('success')), result.get('message')
    return bool(result), None


def _load_roles():
    """(role_names, name->id map) from existing auth.role API if available."""
    try:
        from auth.role import get_role_manager
        getter = getattr(get_role_manager(), 'get_all_roles', None)
        rows = getter() if callable(getter) else None
        names, mapping = [], {}
        for row in rows or []:
            data = _as_dict(row)
            name = data.get('name')
            if name:
                names.append(str(name))
                if data.get('id') is not None:
                    mapping[str(name)] = data['id']
        if names:
            return names, mapping
    except Exception:
        pass
    return list(FALLBACK_ROLES), {}


class UserManagementWindow:
    """ইউজার ম্যানেজমেন্ট এবং সম্পাদনা উইন্ডো"""
    
    def __init__(self, parent, current_user=None, user_data=None, actor_id=None):
        # Optional actor identity (backwards compatible: parent-only calls
        # still open; create/edit/disable/delete then show permission
        # pending/denied instead of silently allowing).
        self.actor = _resolve_actor(current_user, user_data, actor_id)
        self.current_user = current_user if current_user is not None else user_data
        self.actor_id = self.actor['actor_id']
        self.window = tk.Toplevel(parent)
        self.window.title("ইউজার ম্যানেজমেন্ট")
        self.window.geometry("900x600")
        self.window.state('zoomed')
        
        try:
            self.user_manager = get_user_manager() if callable(get_user_manager) else None
        except Exception:
            self.user_manager = None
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
        ttk.Button(top_frame, text="⏸️ নিষ্ক্রিয়/সক্রিয়", command=self.toggle_active).pack(side=tk.RIGHT, padx=5)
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
        self.user_tree.bind('<<TreeviewSelect>>', lambda e: self._on_select())
        
        # তথ্য প্যানেল
        info_frame = ttk.LabelFrame(main_frame, text="ইউজার তথ্য", padding=10)
        info_frame.pack(fill=tk.X, pady=10)
        
        # সংক্ষিপ্ত তথ্য
        self.info_label = ttk.Label(info_frame, text="কোন ইউজার নির্বাচিত নেই", font=('Arial', 10))
        self.info_label.pack(anchor=tk.W)
    
    def _pending(self):
        messagebox.showinfo(
            "সংযোগ বাকি",
            "সংযোগ বাকি / pending — ইউজার সার্ভিস এখনো সংযুক্ত হয়নি।")

    def _on_select(self):
        selection = self.user_tree.selection()
        if not selection:
            self.info_label.config(text="কোন ইউজার নির্বাচিত নেই")
            return
        v = self.user_tree.item(selection[0])['values']
        if len(v) >= 5:
            self.info_label.config(
                text=f"নির্বাচিত: {v[1]} | ভূমিকা: {v[3]} | অবস্থা: {v[4]}")

    def load_users(self):
        """সমস্ত ইউজার লোড করুন (নিষ্ক্রিয়সহ, পাসওয়ার্ড কখনো নয়)"""
        for item in self.user_tree.get_children():
            self.user_tree.delete(item)
        if self.user_manager is None:
            self.info_label.config(text="সংযোগ বাকি / pending — ইউজার সার্ভিস পাওয়া যায়নি")
            return
        try:
            getter = getattr(self.user_manager, 'get_all_users', None)
            if not callable(getter):
                self.info_label.config(text="সংযোগ বাকি / pending — ইউজার তালিকা পাওয়া যায়নি")
                return
            try:
                users = getter(include_inactive=True)
            except TypeError:
                users = getter()
            count = 0
            for raw in users or []:
                user = _as_dict(raw)
                status = "সক্রিয়" if user.get('is_active', True) else "নিষ্ক্রিয়"
                self.user_tree.insert('', 'end', values=(
                    user.get('id', ''),
                    user.get('username', ''),
                    user.get('email', '') or '',
                    user.get('role_name') or user.get('role') or '—',
                    status,
                    str(user.get('created_at') or '')[:10],
                ))
                count += 1
            self.info_label.config(text=f"মোট ইউজার: {count}")
        except Exception:
            self.info_label.config(text="সংযোগ বাকি / pending — ইউজার লোড করা যায়নি")

    def add_new_user(self):
        """নতুন ইউজার যোগ করুন"""
        if not _require_actor_permission(self.actor, 'create_user', 'manage_users'):
            return
        if self.user_manager is None:
            self._pending()
            return
        dialog = UserEditDialog(self.window, self.user_manager, is_new=True,
                                current_user=self.current_user, actor_id=self.actor_id)
        self.window.wait_window(dialog.window)
        if dialog.result:
            self.load_users()
            messagebox.showinfo("সফল", "ইউজার যোগ হয়েছে")

    def _selected(self):
        selection = self.user_tree.selection()
        if not selection:
            messagebox.showwarning("সতর্কতা", "ইউজার নির্বাচন করুন")
            return None, None
        values = self.user_tree.item(selection[0])['values']
        return values[0], values[1] if len(values) > 1 else ''

    def edit_user(self):
        """ইউজার সম্পাদনা করুন"""
        if not _require_actor_permission(self.actor, 'update_user', 'manage_users'):
            return
        user_id, _name = self._selected()
        if user_id is None:
            return
        if self.user_manager is None:
            self._pending()
            return
        try:
            getter = getattr(self.user_manager, 'get_user', None)
            user = _as_dict(getter(user_id)) if callable(getter) else {}
            if not user:
                messagebox.showinfo("সংযোগ বাকি",
                                    "সংযোগ বাকি / pending — ইউজারের তথ্য পাওয়া যায়নি।")
                return
            dialog = UserEditDialog(self.window, self.user_manager, user_data=user,
                                    current_user=self.current_user, actor_id=self.actor_id)
            self.window.wait_window(dialog.window)
            if dialog.result:
                self.load_users()
                messagebox.showinfo("সফল", "ইউজার আপডেট হয়েছে")
        except Exception:
            messagebox.showerror("ত্রুটি", "ইউজার সম্পাদনা করা যায়নি")

    def toggle_active(self):
        """কর্মী নিষ্ক্রিয়/সক্রিয় করুন (disable/enable)"""
        if not _require_actor_permission(self.actor, 'update_user', 'manage_users'):
            return
        user_id, username = self._selected()
        if user_id is None:
            return
        if self.user_manager is None:
            self._pending()
            return
        selection = self.user_tree.selection()
        values = self.user_tree.item(selection[0])['values']
        currently_active = len(values) < 5 or values[4] == "সক্রিয়"
        action = "নিষ্ক্রিয়" if currently_active else "সক্রিয়"
        if not messagebox.askyesno("নিশ্চিত করুন", f"'{username}' {action} করতে চান?"):
            return
        try:
            # Prefer the dedicated disable/enable API (self-disable and
            # last-admin guards + audit); fall back to update_user.
            toggler = getattr(self.user_manager,
                              'disable_user' if currently_active else 'enable_user',
                              None)
            if callable(toggler):
                ok, msg = _result_ok(_call_with_actor(toggler, user_id,
                                                      actor=self.actor))
            else:
                updater = getattr(self.user_manager, 'update_user', None)
                if not callable(updater):
                    self._pending()
                    return
                ok, msg = _result_ok(_call_with_actor(
                    updater, user_id, actor=self.actor,
                    is_active=0 if currently_active else 1))
            if ok:
                self.load_users()
                messagebox.showinfo("সফল", f"ইউজার {action} হয়েছে")
            else:
                messagebox.showerror("ত্রুটি", msg or f"{action} করা যায়নি")
        except Exception:
            messagebox.showerror("ত্রুটি", f"{action} করা যায়নি")

    def delete_user(self):
        """ইউজার মুছুন (existing soft-delete API)"""
        if not _require_actor_permission(self.actor, 'delete_user', 'manage_users'):
            return
        user_id, username = self._selected()
        if user_id is None:
            return
        if self.user_manager is None:
            self._pending()
            return
        if messagebox.askyesno("নিশ্চিত করুন", f"'{username}' মুছতে চান?"):
            try:
                deleter = getattr(self.user_manager, 'delete_user', None)
                if not callable(deleter):
                    self._pending()
                    return
                ok, msg = _result_ok(_call_with_actor(deleter, user_id, actor=self.actor))
                if ok:
                    self.load_users()
                    messagebox.showinfo("সফল", "ইউজার মুছা হয়েছে")
                else:
                    messagebox.showerror("ত্রুটি", msg or "মুছা যায়নি")
            except Exception:
                messagebox.showerror("ত্রুটি", "মুছা যায়নি")


class UserEditDialog:
    """ইউজার সম্পাদনা ডায়ালগ"""
    
    def __init__(self, parent, user_manager, is_new=False, user_data=None,
                 current_user=None, actor_id=None):
        # user_data is the TARGET user being edited (existing meaning);
        # current_user/actor_id identify the actor for the permission gate.
        self.actor = _resolve_actor(current_user, None, actor_id)
        self.current_user = current_user
        self.actor_id = self.actor['actor_id']
        self.window = tk.Toplevel(parent)
        self.window.title("নতুন ইউজার" if is_new else "ইউজার সম্পাদনা")
        self.window.geometry("400x500")
        self.window.transient(parent)
        self.window.grab_set()
        
        self.user_manager = user_manager
        self.is_new = is_new
        self.user_data = _as_dict(user_data)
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
        self.role_names, self.role_ids = _load_roles()
        current_role = (self.user_data.get('role_name') or self.user_data.get('role')
                        or ('employee' if 'employee' in self.role_names else self.role_names[0]))
        self.role_var = tk.StringVar(value=current_role)
        role_combo = ttk.Combobox(
            main_frame,
            textvariable=self.role_var,
            values=self.role_names,
            state='readonly',
            width=37
        )
        role_combo.pack(fill=tk.X, pady=(0, 10))
        if not self.role_ids:
            ttk.Label(main_frame,
                      text="(ভূমিকা সংযোগ বাকি / pending — ভূমিকা সংরক্ষণ নাও হতে পারে)",
                      font=('Arial', 8)).pack(anchor=tk.W)
        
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
        """পরিবর্তন সংরক্ষণ করুন — existing auth API অনুযায়ী, পাসওয়ার্ড দেখানো নয়"""
        if self.is_new:
            if not _require_actor_permission(self.actor, 'create_user', 'manage_users'):
                return
        elif not _require_actor_permission(self.actor, 'update_user', 'manage_users'):
            return
        username = self.username_var.get().strip()
        email = self.email_var.get().strip()
        fullname = self.fullname_var.get().strip()
        role = self.role_var.get()
        password = self.password_var.get()
        role_id = self.role_ids.get(role)  # None when roles API unavailable

        if not username:
            messagebox.showwarning("সতর্কতা", "ইউজারনেম প্রয়োজন")
            return
        if self.is_new and not password:
            messagebox.showwarning("সতর্কতা", "পাসওয়ার্ড প্রয়োজন")
            return
        try:
            if self.is_new:
                creator = getattr(self.user_manager, 'create_user', None)
                if not callable(creator):
                    messagebox.showinfo("সংযোগ বাকি",
                                        "সংযোগ বাকি / pending — ইউজার তৈরি সংযুক্ত হয়নি।")
                    return
                ok, msg = _result_ok(_call_with_actor(
                    creator, actor=self.actor,
                    username=username, password=password,
                    full_name=fullname or username,
                    email=email or None, role_id=role_id))
                if not ok:
                    messagebox.showerror("ত্রুটি", msg or "সংরক্ষণ ব্যর্থ")
                    return
                if role_id is None:
                    messagebox.showwarning(
                        "ভূমিকা", "ইউজার তৈরি হয়েছে, কিন্তু ভূমিকা সংযোগ বাকি / pending।")
            else:
                updater = getattr(self.user_manager, 'update_user', None)
                if not callable(updater):
                    messagebox.showinfo("সংযোগ বাকি",
                                        "সংযোগ বাকি / pending — ইউজার আপডেট সংযুক্ত হয়নি।")
                    return
                if username != self.user_data.get('username'):
                    messagebox.showwarning(
                        "ইউজারনেম",
                        "ইউজারনেম বদলানো সংযোগ বাকি / pending — বাকি তথ্য সংরক্ষণ হচ্ছে।")
                fields = {'full_name': fullname, 'email': email or None,
                          'is_active': 1 if self.active_var.get() else 0}
                if role_id is not None:
                    fields['role_id'] = role_id
                ok, msg = _result_ok(_call_with_actor(updater, self.user_data.get('id'),
                                                     actor=self.actor, **fields))
                if not ok:
                    messagebox.showerror("ত্রুটি", msg or "সংরক্ষণ ব্যর্থ")
                    return
                if password:
                    # Password change only via existing password-manager API
                    changed = False
                    try:
                        from auth.password_manager import get_password_manager
                        force = getattr(get_password_manager(),
                                        'force_password_change', None)
                        if callable(force):
                            changed, _m = _result_ok(_call_with_actor(
                                force, self.user_data.get('id'), password,
                                actor=self.actor))
                    except Exception:
                        changed = False
                    if not changed:
                        messagebox.showwarning(
                            "পাসওয়ার্ড",
                            "তথ্য সংরক্ষিত, কিন্তু পাসওয়ার্ড বদল সংযোগ বাকি / pending।")
            self.password_var.set("")
            self.result = True
            self.window.destroy()
        except Exception:
            messagebox.showerror("ত্রুটি", "সংরক্ষণ করা যায়নি")
