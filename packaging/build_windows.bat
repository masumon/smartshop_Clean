@echo off
REM SmartShop POS - Windows EXE build (Step 12)
REM Run this ON A WINDOWS PC from the repo root:  packaging\build_windows.bat
REM A Linux/macOS build can never produce the Windows .exe.
setlocal
cd /d "%~dp0.."

echo ================================================
echo SmartShop POS - Building Windows EXE (onedir)
echo ================================================

where python >nul 2>nul
if errorlevel 1 (
    echo ERROR: Python not found. Install Python 3.11+ from python.org
    echo and tick "Add python.exe to PATH", then run this again.
    pause
    exit /b 1
)

if not exist "venv\Scripts\activate.bat" (
    echo Creating virtual environment...
    python -m venv venv
    if errorlevel 1 ( echo ERROR: venv creation failed. & pause & exit /b 1 )
)
call venv\Scripts\activate.bat

echo Installing runtime + build dependencies...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 ( echo ERROR: requirements install failed. & pause & exit /b 1 )
python -m pip install -r packaging\requirements-build.txt
if errorlevel 1 ( echo ERROR: PyInstaller install failed. & pause & exit /b 1 )

echo Building with packaging\SmartShopPOS.spec ...
python -m PyInstaller packaging\SmartShopPOS.spec --noconfirm --clean
if errorlevel 1 ( echo ERROR: PyInstaller build failed. See build\ logs. & pause & exit /b 1 )

REM Verify the exe really exists (never claim success without proof).
set "FOUND="
for /d %%D in (dist\SmartShop-POS-*) do (
    if exist "%%D\%%~nxD.exe" set "FOUND=%%D\%%~nxD.exe"
)
if not defined FOUND (
    echo ERROR: Build finished but no dist\SmartShop-POS-*\*.exe found.
    pause
    exit /b 1
)

echo.
echo ================================================
echo BUILD OK: %FOUND%
echo SHA256:
certutil -hashfile "%FOUND%" SHA256
echo.
echo Next: copy the whole dist\SmartShop-POS-* folder to a writable
echo place such as C:\SmartShopPOS and run the .exe from there.
echo Do NOT copy only the .exe - it needs the files beside it.
echo See packaging\INSTALLER_BANGLA.md for first-run steps.
echo ================================================
pause
