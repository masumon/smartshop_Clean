@echo off
REM SmartShop POS - Environment Setup Script
REM Virtual Environment তৈরি এবং সব প্যাকেজ ইনস্টল করুন

echo ================================================
echo SmartShop POS - Environment Setup
echo ================================================
echo.

REM Python verify করুন
python --version > nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: Python ইনস্টল করা নেই!
    echo অনুগ্রহ করে প্রথমে install_python.bat চালান।
    pause
    exit /b 1
)

echo ✅ Python ফাউন্ড
echo.

REM Virtual Environment তৈরি করুন
echo Virtual environment তৈরি করছি...
python -m venv venv

if errorlevel 1 (
    echo.
    echo ERROR: Virtual environment তৈরি ব্যর্থ হয়েছে।
    pause
    exit /b 1
)

echo ✅ Virtual environment তৈরি হয়েছে
echo.

REM Virtual Environment activate করুন
echo Virtual environment activate করছি...
call venv\Scripts\activate.bat

if errorlevel 1 (
    echo.
    echo ERROR: Virtual environment activate ব্যর্থ হয়েছে।
    pause
    exit /b 1
)

echo ✅ Virtual environment activated
echo.

REM Pip upgrade করুন
echo Pip আপডেট করছি...
python -m pip install --upgrade pip --quiet

echo ✅ Pip আপডেট হয়েছে
echo.

REM প্যাকেজ ইনস্টল করুন
echo প্যাকেজ ইনস্টল করছি (এটি কয়েক মিনিট সময় নিতে পারে)...
echo.

if exist requirements.txt (
    pip install -r requirements.txt
) else (
    echo requirements.txt ফাউন্ড নেই!
    echo ম্যানুয়ালি প্যাকেজ ইনস্টল করছি...
    pip install Flask==2.3.0
    pip install Flask-CORS==4.0.0
    pip install bcrypt==4.0.1
    pip install requests==2.31.0
    pip install python-dotenv==1.0.0
    pip install Werkzeug==2.3.0
    pip install Jinja2==3.1.2
)

if errorlevel 1 (
    echo.
    echo ERROR: প্যাকেজ ইনস্টলেশন ব্যর্থ হয়েছে।
    pause
    exit /b 1
)

echo.
echo ✅ সব প্যাকেজ সফলভাবে ইনস্টল হয়েছে
echo.

REM PyInstaller ইনস্টল করুন
echo PyInstaller ইনস্টল করছি...
pip install pyinstaller --quiet

if errorlevel 1 (
    echo.
    echo ERROR: PyInstaller ইনস্টলেশন ব্যর্থ হয়েছে।
    pause
    exit /b 1
)

echo ✅ PyInstaller ইনস্টল হয়েছে
echo.

echo ================================================
echo Environment Setup সম্পূর্ণ!
echo ================================================
echo.
echo পরবর্তী ধাপ: build_exe.bat চালান
echo.
pause
