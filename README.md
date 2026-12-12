# SmartShop POS v5.0.0

## ⬇️ এক ক্লিকে ডাউনলোড ও ইনস্টল (Windows)

### 👉 [**SmartShop POS ইনস্টলার ডাউনলোড করুন**](https://github.com/masumon/smartshop_Clean/releases/latest)

1. উপরের লিংকে ক্লিক করুন, তারপর **SmartShop-POS-...-Setup.exe** ফাইলে ক্লিক করে ডাউনলোড করুন।
2. ডাউনলোড করা ফাইলে ডাবল-ক্লিক করুন → **Next → Install → Finish**।
3. Desktop-এর **SmartShop POS** আইকনে ক্লিক করুন।
4. প্রথমবার নিজের ইউজারনেম ও পাসওয়ার্ড (কমপক্ষে ১০ অক্ষর, বড় হাতের+ছোট হাতের অক্ষর, সংখ্যা ও চিহ্নসহ) দিয়ে Admin অ্যাকাউন্ট বানান, তারপর লগইন করুন। কোনো ডেমো পাসওয়ার্ড নেই।
5. ইন্টারনেট ছাড়াই দোকানের সব কাজ চলবে।

> ⚠️ প্রথম ইনস্টলার তৈরি হতে একবার GitHub-এ **Actions →
> Windows Installer → Run workflow** চালাতে হবে; সেটা শেষ হলেই
> উপরের লিংকে ইনস্টলার পাওয়া যাবে। তার আগে লিংকে কিছু নাও থাকতে পারে।
> Actions-এ "Windows Installer" না দেখলে আগে `packaging/windows-installer.yml`
> ফাইলের লেখা কপি করে `.github/workflows/windows-installer.yml` নামে নতুন ফাইল বানান।
>
> ইনস্টলারটি GitHub Actions দিয়ে Windows-এ তৈরি হয়
> (`.github/workflows/windows-installer.yml`)। নতুন ইনস্টলার
> প্রকাশ করতে: GitHub-এ **Actions → Windows Installer → Run workflow**।
> Repo private হলে এই ডাউনলোড লিংক শুধু GitHub-এ login করা ও
> repo-তে অনুমতি থাকা ব্যক্তির জন্য কাজ করবে।

দোকানের জন্য অফলাইন-প্রথম POS (Tkinter ডেস্কটপ অ্যাপ + SQLite),
সঙ্গে আলাদা অনলাইন API/সিঙ্ক স্তর। একটাই এন্ট্রি পয়েন্ট: `main.py`,
একটাই সংস্করণের উৎস: `version.py` (5.0.0)।

> **সত্য অবস্থা (2026-12-11):** এই README-র আগের অতিরঞ্জিত
> "সম্পূর্ণ/প্রোডাকশন-রেডি" দাবিগুলো ভুল ছিল, সরিয়ে দেওয়া হয়েছে।
> নিচে যা প্রমাণিত আর যা বাকি — দুটোই স্পষ্ট লেখা আছে।

## যা আছে (কোডে বাস্তব, টেস্টসহ)

- লগইন ও কর্মী অ্যাকাউন্ট: ভূমিকা (Admin/Manager/Cashier/Inventory/
  Service/Viewer + কাস্টম), অনুমতি, লকআউট, সেশন টাইমআউট। কোনো
  ডেমো লগইন/ডিফল্ট পাসওয়ার্ড নেই।
- POS বিক্রি/রিটার্ন/বাকি (atomic), স্টক লেজার, বারকোড, কাস্টমার
  গ্রুপ, কোটেশন, সার্ভিস/ওয়ারেন্টি/লয়ালটি, খরচ, দিন-শেষ হিসাব।
- রিপোর্ট (লাভ = আয় − COGS − খরচ), আসল PDF ও Excel এক্সপোর্ট,
  SQLite ব্যাকআপ/রিস্টোর (integrity যাচাইসহ)।
- আলাদা অনলাইন ডাটাবেস স্কিমা + JWT API (ভূমিকা/rate-limit/
  pagination, idempotent বিক্রি) এবং outbox সিঙ্ক কিউ (delta-only,
  backoff, kill-switch, conflict নিয়ম)। এগুলো লোকাল/টেস্টে প্রমাণিত।
- বাইরের সার্ভিস (পেমেন্ট/SMS/ইমেইল/AI) key ছাড়া সৎভাবে
  "সংযোগ বাকি" (`connection_pending`) দেখায় — ভুয়া সফল নয়।

## যা এখনো বাকি (লাইভ নয়)

- **ABO Enterprise লাইভ সংযোগ:** মালিকের আলাদা অনুমতি ও টেস্ট
  প্রমাণের অপেক্ষায়। POS ABO-র মূল ডাটাবেসে সরাসরি হাত দেবে না;
  আলাদা API/সিঙ্ক দিয়েই হবে।
- **বাইরের সার্ভিসের আসল key:** bKash/Nagad/Rocket/Stripe, SMS,
  ইমেইল, AI — মালিকের অ্যাকাউন্ট/key না পেলে লাইভ হবে না।
- **অনলাইন সার্ভার লাইভ ডিপ্লয়:** হয়নি, কোনো লাইভ URL নেই।
  কনফিগ না থাকলে সিঙ্ক "সংযোগ বাকি" থাকে, অফলাইন POS চলে।
- **মালিকের Windows PC-তে প্রমাণ:** আসল .exe তৈরি, ইনস্টল, চোখে
  দেখে লগইন/বিক্রি/রিপোর্ট যাচাই — এখনো বাকি (Linux থেকে Windows
  .exe বানানো যায় না)।

## চালানো (সোর্স থেকে)

```bash
pip install -r requirements.txt
python main.py
```

প্রথম চালুতে ডাটাবেস তৈরি হয় এবং প্রথম Admin অ্যাকাউন্ট বানাতে
বলে। কোনো ডিফল্ট পাসওয়ার্ড নেই।

## Windows EXE / ইনস্টলার

`packaging/` ফোল্ডার দেখুন:

- `packaging/build_windows.bat` — Windows PC-তে EXE বিল্ড (onedir)
- `packaging/SmartShopPOS.spec` — PyInstaller কনফিগ
- `packaging/installer.iss` — ঐচ্ছিক Inno Setup ইনস্টলার
- `packaging/INSTALLER_BANGLA.md` — বাংলা ধাপে-ধাপে নির্দেশনা

## টেস্ট

```bash
python -m pytest -q
python -m pytest test_step12_packaging.py -q
```

## পুরনো ডকুমেন্ট সম্পর্কে

রিপোতে অনেক পুরনো `*_COMPLETE.md` / `FINAL_*.md` জাতীয় ফাইল আছে
যেগুলোতে অতিরঞ্জিত দাবি রয়েছে। সেগুলো ঐতিহাসিক রেকর্ড হিসেবে
আছে; **বর্তমান সত্য অবস্থার জন্য এই README-ই নির্ভরযোগ্য।** কোনো
পুরনো ফাইলের দাবি এই README-র সঙ্গে না মিললে, এই README ঠিক।

**Developer:** Mumain Ahmed · **Company:** ABO Enterprise ·
**Location:** Sylhet, Bangladesh · **Version:** 5.0.0
