# SmartShop POS - দ্রুত ইনস্টলেশন গাইড

## 🚀 ইনস্টলেশন স্টেপ:

### 1. Python ইনস্টল করুন (যদি ইতিমধ্যে না থাকে):
- [Python.org](https://www.python.org/downloads/) থেকে Python 3.8+ ডাউনলোড করুন
- ইনস্টলেশনের সময় "Add Python to PATH" চেক করুন

### 2. Dependencies ইনস্টল করুন:
```bash
pip install -r requirements.txt
```

### 3. এপ্লিকেশন চালু করুন:

**Linux/Mac:**
```bash
./run.sh
```
অথবা
```bash
python3 main.py
```

**Windows:**
- `run.bat` ফাইলে ডবল ক্লিক করুন
অথবা
```cmd
python main.py
```

### 4. লগইন করুন:
- **Username:** admin
- **Password:** admin123

## 📋 প্রয়োজনীয় সফটওয়্যার:
- Python 3.8 বা তার উপরে
- pip (Python package installer)
- 2GB RAM (4GB recommended)
- 500MB free disk space

## 🔧 সমস্যা সমাধান:

### tkinter error (Linux):
```bash
sudo apt-get install python3-tk
```

### Module not found error:
```bash
pip install -r requirements.txt --upgrade
```

### Permission error (Linux/Mac):
```bash
chmod +x run.sh
```

## 📖 বিস্তারিত গাইড:
- সম্পূর্ণ ডকুমেন্টেশনের জন্য `README_BANGLA.md` দেখুন
- Technical details এর জন্য `README.md` দেখুন
- এনালাইসিস রিপোর্টের জন্য `ANALYSIS_REPORT.md` দেখুন

## 💡 টিপস:
1. প্রথমবার চালানোর সময় database automatically তৈরি হবে
2. Default admin password পরিবর্তন করুন settings থেকে
3. Regular backup নিন backup module থেকে

---
**🎉 আপনার SmartShop POS এখন ব্যবহারের জন্য প্রস্তুত!**
