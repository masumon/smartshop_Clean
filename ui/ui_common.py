"""SmartShop POS - Common UI Components"""
import tkinter as tk
from tkinter import ttk

def create_title_label(parent, text, color='#2563eb'):
    """Create a title label"""
    return tk.Label(parent, text=text, font=('Arial', 18, 'bold'), fg=color)

def create_search_frame(parent, search_var, search_command):
    """Create a search frame"""
    frame = ttk.Frame(parent)
    ttk.Label(frame, text="খুঁজুন:", font=('Arial', 11)).pack(side=tk.LEFT, padx=5)
    entry = ttk.Entry(frame, textvariable=search_var, width=40, font=('Arial', 11))
    entry.pack(side=tk.LEFT, padx=5)
    entry.bind('<KeyRelease>', search_command)
    return frame

def create_button_frame(parent, buttons):
    """Create a button frame with multiple buttons"""
    frame = ttk.Frame(parent)
    for text, command in buttons:
        ttk.Button(frame, text=text, command=command).pack(side=tk.LEFT, padx=5)
    return frame

def show_info(title, message):
    """Show info message"""
    from tkinter import messagebox
    messagebox.showinfo(title, message)

def show_error(title, message):
    """Show error message"""
    from tkinter import messagebox
    messagebox.showerror(title, message)

def show_warning(title, message):
    """Show warning message"""
    from tkinter import messagebox
    messagebox.showwarning(title, message)

def ask_yes_no(title, message):
    """Ask yes/no question"""
    from tkinter import messagebox
    return messagebox.askyesno(title, message)
