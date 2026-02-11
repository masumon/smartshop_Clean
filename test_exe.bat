@echo off
REM SmartShop POS - EXE Test Script
REM তৈরি করা EXE পরীক্ষা করুন

echo ================================================
echo SmartShop POS - Testing EXE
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
echo EXE চালু করছি...
echo.
echo === EXE শুরু হচ্ছে ===
echo আপনার ডিফল্ট ব্রাউজার স্বয়ংক্রিয়ভাবে খোলা হবে।
echo.
echo ওয়েবসাইট: http://localhost:5000
echo.
echo EXE বন্ধ করতে: Ctrl+C চাপুন
echo.
echo ===========================
echo.

REM EXE চালান
"dist\SmartShop-POS-5.0.0.exe"

echo.
echo EXE বন্ধ হয়েছে।
pause
