"""SMS Templates"""
SMS_TEMPLATES = {
    'sale_confirmation': 'আপনার ক্রয়ের জন্য ধন্যবাদ। Invoice: {invoice_no}, Amount: {amount}',
    'payment_reminder': 'আপনার {amount} টাকা বকেয়া আছে। অনুগ্রহ করে পেমেন্ট করুন।',
    'low_stock_alert': 'Stock Alert: {product_name} এর stock কম ({quantity})',
    'warranty_expiry': 'আপনার {product_name} এর warranty {days} দিনে শেষ হবে।'
}

def get_template(template_name, **kwargs):
    template = SMS_TEMPLATES.get(template_name, '')
    return template.format(**kwargs)
