"""SmartShop POS - Common UI Components (Step 11 modernised).

Same function signatures as before — every existing caller keeps working —
but touch-sized, theme-aware and simple-Bangla.  ``show_pending`` is the
one honest সংযোগ বাকি dialog for features whose service is not connected
yet: a button that opens it is never a dead button and never fakes success.
"""
import tkinter as tk
from tkinter import ttk


def create_title_label(parent, text, color='#2563eb'):
    """Create a title label."""
    return tk.Label(parent, text=text, font=('Arial', 18, 'bold'), fg=color)


def create_search_frame(parent, search_var, search_command):
    """Search box: label + entry, Esc clears, live search on typing."""
    frame = ttk.Frame(parent)
    ttk.Label(frame, text="🔍 খুঁজুন:", font=('Arial', 11, 'bold')).pack(
        side=tk.LEFT, padx=5)
    entry = ttk.Entry(frame, textvariable=search_var, width=40,
                      font=('Arial', 11))
    entry.pack(side=tk.LEFT, padx=5)
    entry.bind('<KeyRelease>', search_command)

    def _clear(event=None):
        search_var.set('')
        search_command(event)

    entry.bind('<Escape>', _clear)
    ttk.Button(frame, text="✕ মুছুন", command=_clear).pack(
        side=tk.LEFT, padx=5)
    frame.search_entry = entry
    return frame


def create_button_frame(parent, buttons):
    """Button row; each (text, command) becomes a touch-sized button.

    A command of None is refused loudly at build time instead of
    silently creating a dead button.
    """
    frame = ttk.Frame(parent)
    for text, command in buttons:
        if not callable(command):
            raise ValueError(
                f"বাটন '{text}'-এর কোনো কাজ নেই — dead button তৈরি করা "
                "যাবে না; সংযোগ বাকি হলে show_pending ব্যবহার করুন।")
        ttk.Button(frame, text=text, command=command).pack(
            side=tk.LEFT, padx=5, pady=4)
    return frame


def create_status_pill(parent, theme_name=None):
    """Online/offline/sync pill label; .refresh() re-reads real state."""
    from ui.ui_theme import live_connection_status, palette_for
    palette = palette_for(theme_name) if theme_name else None
    label = tk.Label(parent, text="", font=('Arial', 10, 'bold'),
                     padx=10, pady=6)
    if palette:
        label.config(bg=palette['card_bg'])

    def refresh():
        text, colour_key = live_connection_status()
        label.config(text=text)
        if palette:
            label.config(fg=palette.get(colour_key, palette['text_light']))
        return text

    label.refresh = refresh
    refresh()
    return label


def show_info(title, message):
    """Show info message."""
    from tkinter import messagebox
    messagebox.showinfo(title, message)


def show_error(title, message):
    """Show error message."""
    from tkinter import messagebox
    messagebox.showerror(title, message)


def show_warning(title, message):
    """Show warning message."""
    from tkinter import messagebox
    messagebox.showwarning(title, message)


def show_pending(section="এই অংশ"):
    """Honest সংযোগ বাকি dialog — never fake success, never dead."""
    from tkinter import messagebox
    from ui.ui_theme import pending_message
    messagebox.showwarning("সংযোগ বাকি", pending_message(section))


def pending_command(section="এই অংশ"):
    """A real command for a not-yet-connected feature (shows pending)."""
    return lambda: show_pending(section)


def ask_yes_no(title, message):
    """Ask yes/no question."""
    from tkinter import messagebox
    return messagebox.askyesno(title, message)
