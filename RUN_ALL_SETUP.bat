@echo off
REM SmartShop POS - Complete Automated Setup
REM সব কিছু স্বয়ংক্রিয়ভাবে সেটআপ করুন

setlocal enabledelayedexpansion

echo.
echo ════════════════════════════════════════════════════════════
echo          SmartShop POS - সম্পূর্ণ স্বয়ংক্রিয় সেটআপ
echo ════════════════════════════════════════════════════════════
echo.
echo এটি সব কিছু স্বয়ংক্রিয়ভাবে সেটআপ করবে:
echo   1. Python 3.11 ডাউনলোড এবং ইনস্টল
echo   2. Virtual environment তৈরি
echo   3. সব প্যাকেজ ইনস্টল (Flask, bcrypt, PyInstaller, ইত্যাদি)
echo   4. Windows EXE বিল্ড
echo   5. Distribution প্যাকেজ তৈরি
echo.
echo সময়: ৩০-৪৫ মিনিট
echo.
echo শুরু করতে যেকোনো চাবি চাপুন...
pause

REM প্রশাসক অধিকার যাচাই করুন
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo.
    echo ⚠️  এই স্ক্রিপ্ট প্রশাসক মোডে চালানো প্রয়োজন!
    echo.
    echo পদক্ষেপ:
    echo 1. এই ফাইলে ডান-ক্লিক করুন
    echo 2. "Run as administrator" নির্বাচন করুন
    echo.
    pause
    exit /b 1
)

echo ✅ প্রশাসক মোড: সক্রিয়
echo.

REM ধাপ 1: Python ইনস্টল
echo ════════════════════════════════════════════════════════════
echo ধাপ 1/5: Python 3.11 ইনস্টল করছি...
echo ════════════════════════════════════════════════════════════
echo.

call install_python.bat
if errorlevel 1 (
    echo.
    echo ❌ Python ইনস্টলেশন ব্যর্থ
    pause
    exit /b 1
)

echo.
echo ✅ Python সফলভাবে ইনস্টল হয়েছে
echo.

REM ধাপ 2: Virtual Environment এবং প্যাকেজ
echo ════════════════════════════════════════════════════════════
echo ধাপ 2/5: Virtual Environment সেটআপ করছি...
echo ════════════════════════════════════════════════════════════
echo.

call setup_environment.bat
if errorlevel 1 (
    echo.
    echo ❌ Environment সেটআপ ব্যর্থ
    pause
    exit /b 1
)

echo.
echo ✅ Environment সফলভাবে সেটআপ করা হয়েছে
echo.

REM ধাপ 3: EXE বিল্ড
echo ════════════════════════════════════════════════════════════
echo ধাপ 3/5: Windows EXE বিল্ড করছি...
echo ════════════════════════════════════════════════════════════
echo.

call build_exe.bat
if errorlevel 1 (
    echo.
    echo ❌ EXE বিল্ড ব্যর্থ
    pause
    exit /b 1
)

echo.
echo ✅ EXE সফলভাবে বিল্ড করা হয়েছে
echo.

REM ধাপ 4: Distribution তৈরি
echo ════════════════════════════════════════════════════════════
echo ধাপ 4/5: Distribution প্যাকেজ তৈরি করছি...
echo ════════════════════════════════════════════════════════════
echo.

call create_distribution.bat
if errorlevel 1 (
    echo.
    echo ❌ Distribution তৈরি ব্যর্থ
    pause
    exit /b 1
)

echo.
echo ✅ Distribution সফলভাবে তৈরি করা হয়েছে
echo.

REM ধাপ 5: সারসংক্ষেপ
echo ════════════════════════════════════════════════════════════
echo ধাপ 5/5: সেটআপ সম্পূর্ণ!
echo ════════════════════════════════════════════════════════════
echo.

echo 🎉 SmartShop POS সফলভাবে সেটআপ করা হয়েছে!
echo.
echo ✅ তৈরি করা ফাইলগুলি:
echo   - EXE: dist\SmartShop-POS-5.0.0.exe
echo   - Distribution: SmartShop-POS-Distribution\
echo.
echo পরবর্তী ধাপ:
echo.
echo অপশন 1: সরাসরি চালান
echo   ডাবল-ক্লিক করুন: dist\SmartShop-POS-5.0.0.exe
echo.
echo অপশন 2: পরীক্ষা করুন
echo   চালান: test_exe.bat
echo.
echo অপশন 3: অন্যদের শেয়ার করুন
echo   ফোল্ডার: SmartShop-POS-Distribution\
echo   এই ফোল্ডারের সবকিছু শেয়ার করুন
echo.

pause
