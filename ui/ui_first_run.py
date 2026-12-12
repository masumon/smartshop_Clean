"""First-run Admin setup window (simple Bangla, no demo password)."""
import tkinter as tk
from tkinter import messagebox


def run_first_run_setup():
    """Show setup dialog; return True when the Admin was created."""
    from core.first_run import create_first_admin, needs_first_run_setup
    if not needs_first_run_setup():
        return True

    root = tk.Tk()
    root.title("SmartShop POS - প্রথম সেটআপ")
    root.geometry("420x420")
    try:
        root.eval("tk::PlaceWindow . center")
    except Exception:
        pass
    done = {"ok": False}

    tk.Label(root, text="🏪 SmartShop POS", font=("Arial", 18, "bold")).pack(pady=(20, 4))
    tk.Label(root, text="প্রথমবারের সেটআপ: মালিকের (Admin) অ্যাকাউন্ট বানান",
             font=("Arial", 11)).pack(pady=4)
    tk.Label(root, text="নিজের পছন্দের ইউজারনেম ও পাসওয়ার্ড দিন (কমপক্ষে ১০ অক্ষর, বড় হাতের+ছোট হাতের অক্ষর, সংখ্যা ও চিহ্নসহ)।\nএই পাসওয়ার্ড মনে রাখুন — কোনো ডিফল্ট পাসওয়ার্ড নেই।",
             font=("Arial", 10)).pack(pady=6)

    fields = {}
    for key, label, show in (("username", "ইউজারনেম", ""),
                             ("full_name", "আপনার নাম", ""),
                             ("password", "পাসওয়ার্ড", "*"),
                             ("confirm", "পাসওয়ার্ড আবার দিন", "*")):
        tk.Label(root, text=label, font=("Arial", 11)).pack(anchor="w", padx=40)
        entry = tk.Entry(root, font=("Arial", 12), show=show)
        entry.pack(fill=tk.X, padx=40, pady=(0, 8))
        fields[key] = entry
    fields["username"].focus_set()

    def submit():
        result = create_first_admin(
            fields["username"].get(), fields["password"].get(),
            fields["confirm"].get(),
            full_name=fields["full_name"].get().strip() or "Administrator")
        if result.get("success"):
            done["ok"] = True
            messagebox.showinfo("সফল", "Admin অ্যাকাউন্ট তৈরি হয়েছে। এখন লগইন করুন।")
            root.destroy()
        else:
            messagebox.showerror("হয়নি", result.get("message", "আবার চেষ্টা করুন"))

    tk.Button(root, text="অ্যাকাউন্ট বানান", command=submit,
              font=("Arial", 13, "bold"), pady=10).pack(fill=tk.X, padx=40, pady=10)
    root.bind("<Return>", lambda e: submit())
    root.mainloop()
    return done["ok"]
