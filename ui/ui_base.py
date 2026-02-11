"""SmartShop POS - UI Base Classes for flexible window/frame loading"""
import tkinter as tk
from tkinter import ttk


class BaseUIWindow:
    """উইন্ডো বা ফ্রেম উভয়েই লোড করা যায় এমন বেস ক্লাস"""
    
    def __init__(self, parent, title=None, width=None, height=None):
        """
        Initialize UI that can be loaded in a window or frame
        
        Args:
            parent: Either a Tk/Toplevel window or a Frame
            title: Window title (if creating Toplevel)
            width: Window width (if creating Toplevel)
            height: Window height (if creating Toplevel)
        """
        self.parent = parent
        self.is_toplevel = False
        
        # Check if parent is a window or a frame
        if isinstance(parent, (tk.Tk, tk.Toplevel)):
            self.window = parent
            if title:
                parent.title(title)
            if width and height:
                parent.geometry(f"{width}x{height}")
        else:
            # Parent is a frame or similar
            self.window = parent
            self.is_toplevel = False
        
        self.main_frame = None
        self._setup_main_frame()
    
    def _setup_main_frame(self):
        """সেটআপ করুন মূল ফ্রেম"""
        if isinstance(self.window, (tk.Tk, tk.Toplevel)):
            self.main_frame = ttk.Frame(self.window, padding=10)
            self.main_frame.pack(fill=tk.BOTH, expand=True)
        else:
            # এটি ইতিমধ্যে একটি ফ্রেম, সরাসরি ব্যবহার করুন
            self.main_frame = self.window
    
    def get_content_frame(self):
        """কন্টেন্ট ফ্রেম পান"""
        return self.main_frame


class BaseWindow:
    """পুরানো-স্টাইল মডিউলের জন্য সামঞ্জস্য ক্লাস"""
    
    def __init__(self, parent):
        """Flexible initialization for both window and frame loading"""
        try:
            # চেষ্টা করুন Toplevel খোলার জন্য
            if isinstance(parent, (tk.Tk, tk.Toplevel)):
                self.window = tk.Toplevel(parent)
            elif isinstance(parent, tk.Frame):
                # যদি এটি ফ্রেম হয়, তাহলে একটি উইন্ডো তৈরি করুন
                root = parent.winfo_toplevel()
                self.window = tk.Toplevel(root)
            else:
                # ডিফল্ট - Toplevel তৈরি করার চেষ্টা করুন
                self.window = tk.Toplevel(parent)
        except Exception as e:
            # যদি ব্যর্থ হয়, তাহলে parent ব্যবহার করুন
            self.window = parent
        
        self.is_standalone = isinstance(self.window, tk.Toplevel)
    
    def create_frame(self, parent=None, **kwargs):
        """ফ্রেম তৈরি করুন যা উভয় জায়গায় কাজ করে"""
        if parent is None:
            parent = self.window
        
        frame = ttk.Frame(parent, **kwargs)
        return frame
    
    def pack_frame(self, frame, **kwargs):
        """ফ্রেম প্যাক করুন"""
        frame.pack(**kwargs)
        return frame


def load_ui_window(parent, window_class, *args, **kwargs):
    """
    যেকোনো UI মডিউল লোড করুন - উইন্ডো বা ফ্রেম উভয়েই
    
    Usage:
        load_ui_window(parent_frame, MyWindowClass)
    """
    try:
        # প্রথমে চেষ্টা করুন সাধারণভাবে উইন্ডো তৈরি করতে
        instance = window_class(parent, *args, **kwargs)
        return instance
    except TypeError as e:
        # যদি ব্যর্থ হয় (কারণ parent একটি ফ্রেম), তাহলে উইন্ডো তৈরি করুন
        if "Toplevel" in str(e) or "window" in str(e).lower():
            root = parent.winfo_toplevel() if hasattr(parent, 'winfo_toplevel') else parent
            instance = window_class(root, *args, **kwargs)
            return instance
        else:
            raise


def make_compatible(window_class):
    """ডেকোরেটর: যেকোনো উইন্ডো ক্লাসকে ফ্রেম-সামঞ্জস্যপূর্ণ করে তুলুন"""
    original_init = window_class.__init__
    
    def new_init(self, parent, *args, **kwargs):
        # যদি parent একটি ফ্রেম হয়, তাহলে একটি উইন্ডো পান
        if isinstance(parent, tk.Frame) and not isinstance(parent, (tk.Tk, tk.Toplevel)):
            parent = parent.winfo_toplevel()
        
        original_init(self, parent, *args, **kwargs)
    
    window_class.__init__ = new_init
    return window_class
