"""SmartShop POS - AI Module UI"""
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from ai_module.ai_assistant import get_ai_assistant
from datetime import datetime

class AIModuleWindow:
    """AI সহায়ক এবং ইনসাইট উইন্ডো"""
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("🤖 AI সহায়ক এবং ইনসাইট")
        self.window.geometry("1200x700")
        
        self.ai = get_ai_assistant()
        self.setup_ui()
        self.load_insights()
    
    def setup_ui(self):
        """UI সেটআপ"""
        main_frame = ttk.Frame(self.window, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        # Title
        tk.Label(main_frame, text="🤖 AI সহায়ক এবং ইনসাইট", font=('Arial', 18, 'bold'), fg='#2563eb').pack(pady=10)
        
        # Notebook (tabs)
        notebook = ttk.Notebook(main_frame)
        notebook.pack(fill=tk.BOTH, expand=True, pady=10)
        
        # Sales Insights Tab
        sales_frame = ttk.Frame(notebook)
        notebook.add(sales_frame, text="বিক্রয় ইনসাইট")
        self.setup_sales_insights(sales_frame)
        
        # Stock Prediction Tab
        stock_frame = ttk.Frame(notebook)
        notebook.add(stock_frame, text="স্টক পূর্বাভাস")
        self.setup_stock_prediction(stock_frame)
        
        # Assistant Tab
        assistant_frame = ttk.Frame(notebook)
        notebook.add(assistant_frame, text="চ্যাট সহায়ক")
        self.setup_assistant(assistant_frame)
        
        # Recommendations Tab
        recommendations_frame = ttk.Frame(notebook)
        notebook.add(recommendations_frame, text="সুপারিশ")
        self.setup_recommendations(recommendations_frame)
    
    def setup_sales_insights(self, frame):
        """বিক্রয় ইনসাইট"""
        content = ttk.LabelFrame(frame, text="বিক্রয় বিশ্লেষণ", padding=20)
        content.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        self.sales_text = scrolledtext.ScrolledText(content, width=100, height=30, font=('Arial', 10))
        self.sales_text.pack(fill=tk.BOTH, expand=True)
        
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, padx=10, pady=10)
        ttk.Button(btn_frame, text="বিশ্লেষণ আপডেট করুন", command=self.update_sales_insights).pack(side=tk.LEFT, padx=5)
    
    def setup_stock_prediction(self, frame):
        """স্টক পূর্বাভাস"""
        content = ttk.LabelFrame(frame, text="স্টক পূর্বাভাস এবং সুপারিশ", padding=20)
        content.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        self.stock_text = scrolledtext.ScrolledText(content, width=100, height=30, font=('Arial', 10))
        self.stock_text.pack(fill=tk.BOTH, expand=True)
        
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, padx=10, pady=10)
        ttk.Button(btn_frame, text="পূর্বাভাস আপডেট করুন", command=self.update_stock_prediction).pack(side=tk.LEFT, padx=5)
    
    def setup_assistant(self, frame):
        """চ্যাট সহায়ক"""
        content = ttk.Frame(frame)
        content.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # Chat display
        self.chat_text = scrolledtext.ScrolledText(content, width=100, height=20, font=('Arial', 10), state=tk.DISABLED)
        self.chat_text.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        
        # Input frame
        input_frame = ttk.Frame(content)
        input_frame.pack(fill=tk.X, pady=10)
        
        ttk.Label(input_frame, text="প্রশ্ন জিজ্ঞাসা করুন:", font=('Arial', 11)).pack(anchor=tk.W)
        self.question_var = tk.StringVar()
        question_entry = ttk.Entry(input_frame, textvariable=self.question_var, width=80)
        question_entry.pack(fill=tk.X, pady=5)
        
        btn_frame = ttk.Frame(input_frame)
        btn_frame.pack(fill=tk.X, pady=5)
        ttk.Button(btn_frame, text="প্রশ্ন পাঠান", command=self.send_question).pack(side=tk.LEFT, padx=5)
    
    def setup_recommendations(self, frame):
        """সুপারিশ"""
        content = ttk.LabelFrame(frame, text="AI সুপারিশ এবং পরামর্শ", padding=20)
        content.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        self.recommendations_text = scrolledtext.ScrolledText(content, width=100, height=30, font=('Arial', 10))
        self.recommendations_text.pack(fill=tk.BOTH, expand=True)
        
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill=tk.X, padx=10, pady=10)
        ttk.Button(btn_frame, text="সুপারিশ আপডেট করুন", command=self.update_recommendations).pack(side=tk.LEFT, padx=5)
    
    def load_insights(self):
        """লোড ইনসাইট"""
        try:
            self.update_sales_insights()
            self.update_stock_prediction()
            self.update_recommendations()
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"ইনসাইট লোড করতে ব্যর্থ: {str(e)}")
    
    def update_sales_insights(self):
        """বিক্রয় ইনসাইট আপডেট করুন"""
        try:
            insights = self.ai.get_sales_insights()
            self.sales_text.delete('1.0', tk.END)
            self.sales_text.insert('1.0', insights)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"বিক্রয় ইনসাইট ব্যর্থ: {str(e)}")
    
    def update_stock_prediction(self):
        """স্টক পূর্বাভাস আপডেট করুন"""
        try:
            prediction = self.ai.get_stock_prediction()
            self.stock_text.delete('1.0', tk.END)
            self.stock_text.insert('1.0', prediction)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"স্টক পূর্বাভাস ব্যর্থ: {str(e)}")
    
    def update_recommendations(self):
        """সুপারিশ আপডেট করুন"""
        try:
            recommendations = self.ai.get_recommendations()
            self.recommendations_text.delete('1.0', tk.END)
            self.recommendations_text.insert('1.0', recommendations)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"সুপারিশ লোড ব্যর্থ: {str(e)}")
    
    def send_question(self):
        """প্রশ্ন পাঠান"""
        question = self.question_var.get()
        if not question:
            messagebox.showwarning("সতর্কতা", "প্রশ্ন লিখুন")
            return
        
        try:
            self.chat_text.config(state=tk.NORMAL)
            self.chat_text.insert(tk.END, f"\n👤 আপনি: {question}\n")
            
            response = self.ai.get_response(question)
            self.chat_text.insert(tk.END, f"🤖 AI: {response}\n")
            self.chat_text.config(state=tk.DISABLED)
            self.question_var.set("")
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"প্রশ্ন প্রসেস ব্যর্থ: {str(e)}")
