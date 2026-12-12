@echo off
REM SmartShop POS - Deploy to Google Cloud Platform
REM Google Cloud-এ SmartShop POS ডিপ্লয় করুন

echo ================================================
echo SmartShop POS - Google Cloud Deployment
echo ================================================
echo.

REM Google Cloud SDK যাচাই করুন
gcloud --version > nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: Google Cloud SDK ইনস্টল করা নেই!
    echo.
    echo ইনস্টল করুন: https://cloud.google.com/sdk/docs/install-sdk
    echo.
    pause
    exit /b 1
)

echo ✅ Google Cloud SDK ফাউন্ড
echo.

REM গুগল ক্লাউড লগইন যাচাই করুন
gcloud auth list | findstr "ACTIVE" > nul 2>&1
if errorlevel 1 (
    echo.
    echo ⚠️  আপনি Google Cloud এ লগইন করা নেই।
    echo.
    echo লগইন করছি...
    gcloud auth login
)

echo ✅ Google Cloud লগইন সম্পূর্ণ
echo.

REM প্রজেক্ট ID নিন
for /f "tokens=*" %%A in ('gcloud config get-value project') do set PROJECT_ID=%%A

if "%PROJECT_ID%"=="" (
    echo.
    echo ⚠️  কোনো GCP প্রজেক্ট নির্বাচিত নেই।
    echo.
    echo প্রজেক্ট তৈরি করছি...
    set /p PROJECT_NAME="প্রজেক্টের নাম দিন (ডিফল্ট: smartshop-pos-cloud): "
    if "%PROJECT_NAME%"=="" set PROJECT_NAME=smartshop-pos-cloud

    gcloud projects create %PROJECT_NAME%
    gcloud config set project %PROJECT_NAME%
    set PROJECT_ID=%PROJECT_NAME%
)

echo ✅ প্রজেক্ট: %PROJECT_ID%
echo.

REM Billing যাচাই করুন
echo Billing যাচাই করছি...
gcloud billing accounts list > nul 2>&1
if errorlevel 1 (
    echo.
    echo ⚠️  Billing সেটআপ প্রয়োজন!
    echo Google Cloud Console এ যান: https://console.cloud.google.com/billing
    echo.
    pause
    exit /b 1
)

echo ✅ Billing সক্রিয়
echo.

REM ফাইল যাচাই করুন
if not exist "app.yaml" (
    echo.
    echo ERROR: app.yaml ফাইল ফাউন্ড নেই!
    pause
    exit /b 1
)

if not exist "requirements.txt" (
    echo.
    echo ERROR: requirements.txt ফাইল ফাউন্ড নেই!
    pause
    exit /b 1
)

if not exist "main.py" (
    echo.
    echo ERROR: main.py ফাইল ফাউন্ড নেই!
    pause
    exit /b 1
)

echo ✅ সব ফাইল ফাউন্ড
echo.

REM Deployment শুরু করুন
echo ================================================
echo Google Cloud-এ SmartShop POS ডিপ্লয় করছি...
echo ================================================
echo.
echo এটি ১०-१५ মিনিট সময় নিতে পারে...
echo.

gcloud app deploy --quiet

if errorlevel 1 (
    echo.
    echo ERROR: ডিপ্লয়মেন্ট ব্যর্থ!
    echo.
    echo লগ দেখুন:
    echo gcloud app logs read
    echo.
    pause
    exit /b 1
)

echo.
echo ================================================
echo ✅ ডিপ্লয়মেন্ট সফল!
echo ================================================
echo.

REM Application URL পান
for /f "tokens=*" %%A in ('gcloud app describe --format="value(defaultHostname)"') do set APP_URL=%%A

echo.
echo 🌐 আপনার SmartShop POS এখন লাইভ!
echo.
echo URL: https://%APP_URL%
echo.
echo ব্রাউজারে খুলছি...
start https://%APP_URL%

echo.
echo অপশন:
echo 1. লগ দেখুন:          gcloud app logs read
echo 2. রিয়েল-টাইম লগ:     gcloud app logs read -f
echo 3. ড্যাশবোর্ড:          https://console.cloud.google.com
echo.

pause
