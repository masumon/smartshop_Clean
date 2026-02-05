@echo off
REM SmartShop POS - Python Installer for Windows
REM এই স্ক্রিপ্ট Python 3.11 ডাউনলোড এবং ইনস্টল করে

echo ================================================
echo SmartShop POS - Python Installation Script
echo ================================================
echo.
echo এই স্ক্রিপ্ট Python 3.11 ডাউনলোড করবে এবং ইনস্টল করবে।
echo অপেক্ষা করুন...
echo.

REM Python ডাউনলোড করুন (offline installer)
echo Python ডাউনলোড করছি...
powershell -Command "(New-Object Net.WebClient).DownloadFile('https://www.python.org/ftp/python/3.11.8/python-3.11.8-amd64.exe', '%TEMP%\python-3.11.8-amd64.exe')"

if not exist "%TEMP%\python-3.11.8-amd64.exe" (
    echo.
    echo ERROR: Python ডাউনলোড ব্যর্থ হয়েছে।
    echo অনুগ্রহ করে ম্যানুয়ালি ডাউনলোড করুন: https://www.python.org/downloads/
    pause
    exit /b 1
)

REM Python ইনস্টল করুন
echo.
echo Python ইনস্টল করছি...
echo এটি কয়েক মিনিট সময় নিতে পারে...
echo.

REM ইনস্টলেশন অপশন:
REM /quiet - নীরবে ইনস্টল করুন
REM /passive - প্রগতি দেখান কিন্তু পুষ্টি না দেওয়া
REM InstallAllUsers=1 - সব ইউজারদের জন্য
REM PrependPath=1 - PATH এ যুক্ত করুন
REM TargetDir=C:\Python311 - ইনস্টল ডিরেক্টরি

"%TEMP%\python-3.11.8-amd64.exe" /quiet InstallAllUsers=1 PrependPath=1 TargetDir=C:\Python311

if errorlevel 1 (
    echo.
    echo ERROR: Python ইনস্টলেশন ব্যর্থ হয়েছে।
    pause
    exit /b 1
)

REM Python ভেরিফাই করুন
echo.
echo Python ইনস্টলেশন ভেরিফাই করছি...
python --version

if errorlevel 1 (
    echo.
    echo WARNING: Python কমান্ড কাজ করছে না।
    echo কমান্ড প্রম্পট পুনরায় চালু করুন এবং পুনরায় চেষ্টা করুন।
    pause
    exit /b 1
)

echo.
echo ✅ Python সফলভাবে ইনস্টল হয়েছে!
echo.
echo পরবর্তী ধাপ: setup_environment.bat চালান
pause
