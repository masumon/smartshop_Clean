@echo off
REM SmartShop POS - Distribution Package Creator
REM বিতরণ প্যাকেজ তৈরি করুন যা অন্যদের শেয়ার করা যায়

echo ================================================
echo SmartShop POS - Creating Distribution Package
echo ================================================
echo.

REM EXE যাচাই করুন
if not exist "dist\SmartShop-POS-5.0.0.exe" (
    echo.
    echo ERROR: EXE ফাউন্ড নেই!
    echo অনুগ্রহ করে প্রথমে build_exe.bat চালান।
    pause
    exit /b 1
)

echo ✅ EXE ফাউন্ড
echo.

REM Distribution ফোল্ডার তৈরি করুন
if exist "SmartShop-POS-Distribution" (
    echo Distribution ফোল্ডার মুছছি...
    rmdir /s /q "SmartShop-POS-Distribution"
)

mkdir SmartShop-POS-Distribution

echo ✅ Distribution ফোল্ডার তৈরি হয়েছে
echo.

REM EXE কপি করুন
echo EXE কপি করছি...
copy "dist\SmartShop-POS-5.0.0.exe" "SmartShop-POS-Distribution\SmartShop-POS-5.0.0.exe"

echo ✅ EXE কপি করা হয়েছে
echo.

REM .env.example কপি করুন অথবা তৈরি করুন
if exist ".env.example" (
    copy ".env.example" "SmartShop-POS-Distribution\.env.example"
) else (
    REM .env.example তৈরি করুন
    (
        echo # SmartShop POS Configuration
        echo # Configuration উদাহরণ - কনফিগার করে .env নাম দিয়ে সংরক্ষণ করুন
        echo.
        echo PORT=5000
        echo HOST=127.0.0.1
        echo DEBUG_MODE=false
        echo DATABASE_PATH=./smartshop.db
        echo API_SECRET_KEY=your-secret-key-change-in-production
        echo ADMIN_USERNAME=admin
        echo ADMIN_PASSWORD=Change@123456
        echo ENABLE_ANALYTICS=true
        echo ENABLE_CLOUD_SYNC=false
        echo ENABLE_MOBILE_API=true
    ) > "SmartShop-POS-Distribution\.env.example"
)

echo ✅ Configuration উদাহরণ কপি করা হয়েছে
echo.

REM README.txt তৈরি করুন
(
    echo 🛒 SmartShop POS v5.0.0 - Windows এক্সিকিউটেবল
    echo ================================================
    echo.
    echo ইনস্টলেশন:
    echo 1. এই ফোল্ডারের সব ফাইল কোথাও নিরাপদ স্থানে রাখুন
    echo 2. SmartShop-POS-5.0.0.exe ডাবল-ক্লিক করুন
    echo 3. ৫-১০ সেকেন্ড অপেক্ষা করুন (প্রথমবার সময় বেশি লাগতে পারে)
    echo 4. আপনার ডিফল্ট ব্রাউজার স্বয়ংক্রিয়ভাবে খোলা হবে
    echo.
    echo ব্যবহার:
    echo - অ্যাপ্লিকেশন খোলা হবে: http://localhost:5000
    echo - ইন্টারনেট সংযোগ প্রয়োজন নেই (অফলাইন কাজ করে)
    echo - সব ডেটা স্থানীয়ভাবে আপনার কম্পিউটারে সংরক্ষিত
    echo.
    echo কনফিগারেশন:
    echo - .env.example থেকে .env নাম দিয়ে একটি ফাইল তৈরি করুন
    echo - PORT=5000 (ডিফল্ট পোর্ট, পরিবর্তন করতে পারেন)
    echo - DEBUG_MODE=false (উৎপাদনে রাখুন false)
    echo.
    echo সমস্যা সমাধান:
    echo - যদি পোর্ট ৫০০০ ব্যস্ত থাকে: .env এ PORT পরিবর্তন করুন
    echo - অ্যাপ্লিকেশন বন্ধ করতে: কমান্ড প্রম্পটে Ctrl+C চাপুন
    echo - ডেটাবেস রিসেট করতে: smartshop.db ফাইল মুছুন
    echo.
    echo বৈশিষ্ট্য:
    echo ✅ সম্পূর্ণ POS সিস্টেম
    echo ✅ বিক্রয় ব্যবস্থাপনা
    echo ✅ গ্রাহক ব্যবস্থাপনা
    echo ✅ পণ্য ব্যবস্থাপনা
    echo ✅ ইনভেন্টরি ট্র্যাকিং
    echo ✅ আর্থিক রিপোর্ট
    echo ✅ বিশ্লেষণ ড্যাশবোর্ড
    echo ✅ মোবাইল API
    echo.
    echo সংস্করণ: 5.0.0
    echo তারিখ: February 6, 2026
    echo ================================================
) > "SmartShop-POS-Distribution\README.txt"

echo ✅ README.txt তৈরি করা হয়েছে
echo.

REM INSTALL.bat তৈরি করুন
(
    echo @echo off
    echo REM SmartShop POS Launcher
    echo echo 🛒 SmartShop POS v5.0.0 শুরু করছি...
    echo echo অপেক্ষা করুন...
    echo echo.
    echo SmartShop-POS-5.0.0.exe
    echo pause
) > "SmartShop-POS-Distribution\INSTALL.bat"

echo ✅ INSTALL.bat তৈরি করা হয়েছে
echo.

REM LICENSE তৈরি করুন
(
    echo SmartShop POS - Version 5.0.0
    echo Enterprise POS System
    echo.
    echo License: MIT (Free to use)
    echo.
    echo ইনস্টলেশন এবং ব্যবহার সম্পূর্ণ বিনামূল্যে।
    echo কোনো সীমাবদ্ধতা নেই।
    echo.
    echo For support, visit: https://smartshop.local
) > "SmartShop-POS-Distribution\LICENSE.txt"

echo ✅ LICENSE.txt তৈরি করা হয়েছে
echo.

REM Distribution প্যাকেজ সম্পূর্ণ
echo ================================================
echo Distribution Package সম্পূর্ণ!
echo ================================================
echo.
echo অবস্থান: SmartShop-POS-Distribution\
echo.
echo ফাইলগুলি:
echo - SmartShop-POS-5.0.0.exe (মূল অ্যাপ্লিকেশন)
echo - .env.example (কনফিগারেশন টেমপ্লেট)
echo - README.txt (নির্দেশনা)
echo - INSTALL.bat (স্বয়ংক্রিয় স্টার্টার)
echo - LICENSE.txt (লাইসেন্স তথ্য)
echo.
echo এখন এই ফোল্ডার অন্যদের সাথে শেয়ার করতে পারেন!
echo.
pause
