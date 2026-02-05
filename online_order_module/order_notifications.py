"""Order Notifications"""
from sms_module.sms_provider import SMSProvider

def send_order_confirmation(order_no, phone):
    sms = SMSProvider()
    message = f"আপনার অর্ডার {order_no} কনফার্ম হয়েছে। ধন্যবাদ।"
    return sms.send_sms(phone, message)

def send_delivery_notification(order_no, phone):
    sms = SMSProvider()
    message = f"আপনার অর্ডার {order_no} ডেলিভারি হয়েছে।"
    return sms.send_sms(phone, message)
