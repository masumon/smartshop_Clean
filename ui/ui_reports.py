"""SmartShop POS - Reports Window"""
import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta

class ReportsWindow:
    def __init__(self, parent):
        self.window = tk.Toplevel(parent)
        self.window.title("রিপোর্ট")
        self.window.geometry("1000x700")
        self.setup_ui()
    
    def setup_ui(self):
        tk.Label(self.window, text="📊 রিপোর্ট সিস্টেম", font=('Arial', 18, 'bold'), fg='#2563eb').pack(pady=20)
        
        # Date range selection
        date_frame = ttk.Frame(self.window)
        date_frame.pack(fill=tk.X, padx=20, pady=10)
        
        ttk.Label(date_frame, text="শুরুর তারিখ:", font=('Arial', 11)).pack(side=tk.LEFT, padx=5)
        self.start_date = ttk.Entry(date_frame, width=15)
        self.start_date.insert(0, (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d'))
        self.start_date.pack(side=tk.LEFT, padx=5)
        
        ttk.Label(date_frame, text="শেষ তারিখ:", font=('Arial', 11)).pack(side=tk.LEFT, padx=5)
        self.end_date = ttk.Entry(date_frame, width=15)
        self.end_date.insert(0, datetime.now().strftime('%Y-%m-%d'))
        self.end_date.pack(side=tk.LEFT, padx=5)
        
        # Report types
        reports_frame = ttk.LabelFrame(self.window, text="রিপোর্ট প্রকার", padding=20)
        reports_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        
        reports = [
            ("📈 বিক্রয় রিপোর্ট", self.sales_report, "#4CAF50"),
            ("📦 স্টক রিপোর্ট", self.stock_report, "#2196F3"),
            ("💰 আর্থিক রিপোর্ট", self.finance_report, "#FF9800"),
            ("👥 কাস্টমার রিপোর্ট", self.customer_report, "#9C27B0"),
            ("💸 খরচ রিপোর্ট", self.expense_report, "#F44336"),
            ("🎁 লয়্যালটি রিপোর্ট", self.loyalty_report, "#00BCD4"),
            ("🔧 সার্ভিস রিপোর্ট", self.service_report, "#607D8B"),
            ("📄 কোটেশন রিপোর্ট", self.quotation_report, "#795548"),
        ]
        
        for i, (text, command, color) in enumerate(reports):
            btn = tk.Button(reports_frame, text=text, command=command, bg=color, fg='white', font=('Arial', 12, 'bold'), width=25, height=2)
            btn.grid(row=i//2, column=i%2, padx=10, pady=10)

        # Export / তালিকা — আসল export ফাংশন ও বিক্রয় তালিকার স্ক্রিনে যায়
        actions_frame = ttk.Frame(self.window)
        actions_frame.pack(fill=tk.X, padx=20, pady=10)

        ttk.Button(actions_frame, text="📋 বিক্রয় তালিকা",
                   command=self.open_sales_list).pack(side=tk.LEFT, padx=5)
        ttk.Button(actions_frame, text="📄 PDF এক্সপোর্ট",
                   command=self.export_pdf).pack(side=tk.LEFT, padx=5)
        ttk.Button(actions_frame, text="📊 Excel এক্সপোর্ট",
                   command=self.export_excel).pack(side=tk.LEFT, padx=5)

    def open_sales_list(self):
        """বিক্রয় তালিকার আসল স্ক্রিন খুলুন (DB-র বিক্রয় দেখায়)।"""
        try:
            from ui.ui_sales_list import SalesListWindow
            SalesListWindow(self.window)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"বিক্রয় তালিকা খোলা যায়নি: {str(e)}")

    def _sales_export_data(self):
        """বর্তমান তারিখ-সীমার বিক্রয় সারাংশ — export-এর তথ্য।"""
        from report.sales_report import SalesReport
        start = self.start_date.get()
        end = self.end_date.get()
        report = SalesReport()
        return {
            "start": start,
            "end": end,
            "summary": report.get_summary(start, end),
            "rows": report.get_range_report(start, end),
        }

    def _export(self, kind):
        """PDF/Excel export — আসল ফাংশন ডাকে; না থাকলে সৎ বার্তা দেখায়।"""
        from tkinter import filedialog
        try:
            data = self._sales_export_data()
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"রিপোর্টের তথ্য পাওয়া যায়নি: {str(e)}")
            return
        if kind == "pdf":
            ext, func_name = ".pdf", "export_to_pdf"
            from report.pdf_export import export_to_pdf as export_func
            filetypes = [("PDF ফাইল", "*.pdf")]
        else:
            ext, func_name = ".xlsx", "export_to_excel"
            from report.excel_export import export_to_excel as export_func
            filetypes = [("Excel ফাইল", "*.xlsx")]
        filename = filedialog.asksaveasfilename(
            defaultextension=ext, filetypes=filetypes,
            initialfile=f"sales_report_{data['start']}_to_{data['end']}{ext}")
        if not filename:
            return
        try:
            result = export_func(data, filename)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"এক্সপোর্ট ব্যর্থ: {str(e)}")
            return
        if isinstance(result, dict) and result.get('success'):
            messagebox.showinfo("সফল", f"এক্সপোর্ট হয়েছে।\n{filename}")
        else:
            message = (result.get('message') if isinstance(result, dict)
                       else None)
            messagebox.showwarning(
                "সংযোগ বাকি",
                message or f"সংযোগ বাকি / pending — {func_name} এখনো সংযুক্ত হয়নি।")

    def export_pdf(self):
        """বিক্রয় রিপোর্ট PDF-এ এক্সপোর্ট করুন"""
        self._export("pdf")

    def export_excel(self):
        """বিক্রয় রিপোর্ট Excel-এ এক্সপোর্ট করুন"""
        self._export("excel")
    
    def sales_report(self):
        """Show sales report"""
        try:
            from report.sales_report import SalesReport
            start = self.start_date.get()
            end = self.end_date.get()
            
            report = SalesReport()
            summary = report.get_summary(start, end)
            data = report.get_range_report(start, end)
            
            message = f"""বিক্রয় রিপোর্ট ({start} থেকে {end})
            
মোট বিক্রয়: ৳ {summary.get('total_amount', 0):,.2f}
মোট প্রাপ্ত: ৳ {summary.get('total_paid', 0):,.2f}
মোট বাকি: ৳ {summary.get('total_due', 0):,.2f}
মোট ছাড়: ৳ {summary.get('total_discount', 0):,.2f}
মোট ট্যাক্স: ৳ {summary.get('total_tax', 0):,.2f}
বিক্রয় সংখ্যা: {summary.get('total_sales', 0)}
গড় বিক্রয়: ৳ {summary.get('avg_sale', 0):,.2f}"""
            messagebox.showinfo("বিক্রয় রিপোর্ট", message)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"রিপোর্ট তৈরিতে ব্যর্থ: {str(e)}")
    
    def stock_report(self):
        """Show stock report"""
        try:
            from report.stock_report import StockReport
            report = StockReport()
            summary = report.get_stock_summary()
            
            message = f"""স্টক রিপোর্ট
            
মোট পণ্য: {summary.get('total_products', 0)}
মোট স্টক মূল্য: ৳ {summary.get('total_stock_value', 0):,.2f}
স্টক শেষ: {summary.get('out_of_stock', 0)}
কম স্টক (≤10): {summary.get('low_stock', 0)}"""
            messagebox.showinfo("স্টক রিপোর্ট", message)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"রিপোর্ট তৈরিতে ব্যর্থ: {str(e)}")
    
    def finance_report(self):
        """Show finance report"""
        try:
            from report.finance_report import FinanceReport
            start = self.start_date.get()
            end = self.end_date.get()
            
            report = FinanceReport()
            result = report.get_profit_loss_report(start, end)
            
            message = f"""আর্থিক রিপোর্ট ({start} থেকে {end})
            
মোট রাজস্ব: ৳ {result.get('total_sales', 0):,.2f}
মোট প্রাপ্ত: ৳ {result.get('total_paid', 0):,.2f}
মোট খরচ: ৳ {result.get('total_expenses', 0):,.2f}
লাভ/ক্ষতি: ৳ {result.get('profit', 0):,.2f}
লাভের হার: {result.get('profit_margin', 0):.2f}%"""
            messagebox.showinfo("আর্থিক রিপোর্ট", message)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"রিপোর্ট তৈরিতে ব্যর্থ: {str(e)}")
    
    def customer_report(self):
        """Show customer report"""
        try:
            from report.customer_report import CustomerReport
            report = CustomerReport()
            summary = report.get_customer_summary()
            
            message = f"""কাস্টমার রিপোর্ট
            
মোট কাস্টমার: {summary.get('total_customers', 0)}
মোট ক্রয় মূল্য: ৳ {summary.get('total_purchase_amount', 0):,.2f}
গড় ক্রয়: ৳ {summary.get('avg_purchase', 0):,.2f}
সর্বোচ্চ ক্রয়: ৳ {summary.get('highest_purchase', 0):,.2f}
মোট লয়্যালটি পয়েন্ট: {summary.get('total_loyalty_points', 0)}"""
            messagebox.showinfo("কাস্টমার রিপোর্ট", message)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"রিপোর্ট তৈরিতে ব্যর্থ: {str(e)}")
    
    def expense_report(self):
        """Show expense report"""
        try:
            from report.finance_report import FinanceReport
            start = self.start_date.get()
            end = self.end_date.get()
            
            report = FinanceReport()
            revenue = report.get_revenue_summary(start, end)
            
            message = f"""খরচ এবং রাজস্ব রিপোর্ট ({start} থেকে {end})
            
মোট রাজস্ব: ৳ {revenue.get('total_revenue', 0):,.2f}
মোট ছাড়: ৳ {revenue.get('total_discount', 0):,.2f}
মোট ট্যাক্স: ৳ {revenue.get('total_tax', 0):,.2f}
লেনদেন সংখ্যা: {revenue.get('transaction_count', 0)}"""
            messagebox.showinfo("খরচ রিপোর্ট", message)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"রিপোর্ট তৈরিতে ব্যর্থ: {str(e)}")
    
    def loyalty_report(self):
        """Show loyalty report"""
        try:
            from report.loyalty_report import LoyaltyReport
            report = LoyaltyReport()
            summary = report.get_loyalty_summary()
            
            message = f"""লয়্যালটি প্রোগ্রাম রিপোর্ট
            
মোট সদস্য: {summary.get('total_members', 0)}
মোট পয়েন্ট: {summary.get('total_points', 0)}
গড় পয়েন্ট: {summary.get('avg_points', 0):.0f}
সর্বোচ্চ পয়েন্ট: {summary.get('max_points', 0)}
সক্রিয় সদস্য: {summary.get('active_members', 0)}"""
            messagebox.showinfo("লয়্যালটি রিপোর্ট", message)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"রিপোর্ট তৈরিতে ব্যর্থ: {str(e)}")
    
    def service_report(self):
        """Show service report"""
        try:
            from report.service_report import ServiceReport
            start = self.start_date.get()
            end = self.end_date.get()
            
            report = ServiceReport()
            summary = report.get_service_summary(start, end)
            
            message = f"""সার্ভিস রিপোর্ট ({start} থেকে {end})
            
মোট সার্ভিস: {summary.get('total_services', 0)}
পেন্ডিং: {summary.get('pending', 0)}
চলমান: {summary.get('in_progress', 0)}
সম্পন্ন: {summary.get('completed', 0)}
মোট রাজস্ব: ৳ {summary.get('total_revenue', 0):,.2f}"""
            messagebox.showinfo("সার্ভিস রিপোর্ট", message)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"রিপোর্ট তৈরিতে ব্যর্থ: {str(e)}")
    
    def quotation_report(self):
        """Show quotation report"""
        try:
            from report.quotation_report import QuotationReport
            start = self.start_date.get()
            end = self.end_date.get()
            
            report = QuotationReport()
            summary = report.get_quotation_summary(start, end)
            conversion = report.get_conversion_rate(start, end)
            
            message = f"""কোটেশন রিপোর্ট ({start} থেকে {end})
            
মোট কোটেশন: {summary.get('total_quotations', 0)}
পেন্ডিং: {summary.get('pending', 0)}
রূপান্তরিত: {summary.get('converted', 0)}
প্রত্যাখ্যাত: {summary.get('rejected', 0)}
মোট মূল্য: ৳ {summary.get('total_value', 0):,.2f}
রূপান্তর হার: {conversion.get('conversion_rate', 0):.2f}%"""
            messagebox.showinfo("কোটেশন রিপোর্ট", message)
        except Exception as e:
            messagebox.showerror("ত্রুটি", f"রিপোর্ট তৈরিতে ব্যর্থ: {str(e)}")
