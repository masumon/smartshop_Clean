@echo off
REM SmartShop POS - EXE Builder
REM Windows EXE তৈরি করুন

echo ================================================
echo SmartShop POS - Building Windows EXE
echo ================================================
echo.

REM Virtual environment activate করুন
if not exist "venv\Scripts\activate.bat" (
    echo.
    echo ERROR: Virtual environment ফাউন্ড নেই!
    echo অনুগ্রহ করে প্রথমে setup_environment.bat চালান।
    pause
    exit /b 1
)

call venv\Scripts\activate.bat

echo ✅ Virtual environment activated
echo.

REM main.py যাচাই করুন
if not exist "main.py" (
    echo.
    echo ERROR: main.py ফাউন্ড নেই!
    pause
    exit /b 1
)

echo ✅ main.py ফাউন্ড
echo.

REM EXE বিল্ড করুন
echo Windows EXE তৈরি করছি...
echo এটি ৩-৫ মিনিট সময় নিতে পারে...
echo.

pyinstaller --onefile --windowed ^
    --name "SmartShop-POS-5.0.0" ^
    --icon="" ^
    --distpath ./dist ^
    --buildpath ./build ^
    --specpath ./spec ^
    main.py

if errorlevel 1 (
    echo.
    echo ERROR: EXE তৈরি ব্যর্থ হয়েছে।
    echo Log দেখুন এবং সমস্যা সমাধান করুন।
    pause
    exit /b 1
)

echo.
echo ================================================
echo EXE তৈরি সফলভাবে সম্পন্ন!
echo ================================================
echo.
echo EXE অবস্থান: dist\SmartShop-POS-5.0.0.exe
echo.
echo পরবর্তী ধাপ: test_exe.bat চালান
echo.
pause
