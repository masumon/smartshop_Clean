"""Service Status Tracker"""

SERVICE_STATUS = ['pending', 'in_progress', 'waiting_parts', 'completed', 'cancelled']

STATUS_DESCRIPTIONS = {
    'pending': 'পেন্ডিং (নতুন সার্ভিস রিকোয়েস্ট)',
    'in_progress': 'চলমান (টেকনিশিয়ান কাজ করছে)',
    'waiting_parts': 'অংশের অপেক্ষা (যন্ত্রাংশ অর্ডার করা হয়েছে)',
    'completed': 'সম্পন্ন (সেবা শেষ)',
    'cancelled': 'বাতিল করা হয়েছে'
}

STATUS_COLORS = {
    'pending': '#FF6B6B',
    'in_progress': '#4ECDC4',
    'waiting_parts': '#FFE66D',
    'completed': '#95E1D3',
    'cancelled': '#C7CEEA'
}
