# -*- mode: python ; coding: utf-8 -*-
"""
SmartShop POS - PyInstaller spec (Step 12 packaging).

Build on the OWNER'S WINDOWS PC to get a real Windows .exe:
    pyinstaller packaging\\SmartShopPOS.spec --noconfirm
Output (onedir):  dist\\SmartShop-POS-<version>\\SmartShop-POS-<version>.exe

Why onedir, NOT onefile:
  settings.py resolves BASE_DIR from the location of the code, and the
  SQLite database, logs/ and config/ live under BASE_DIR. A onefile build
  unpacks to a temporary folder that is deleted on exit, so the shop
  database would be lost. Onedir keeps database/, logs/ and config/ inside the
  install folder (PyInstaller 6: under _internal/) in a writable place;
  verify the exact DB location on first run on the Windows PC.

Install the built folder somewhere writable (e.g. C:\\SmartShopPOS),
NOT under "Program Files" (read-only for normal users), or set the
DATABASE_PATH environment variable to an absolute writable path.

Building this spec on Linux produces a Linux binary, never a Windows
.exe. There is no supported cross-compile path here; Windows proof must
happen on a Windows PC.
"""
import os
import sys

# SPECPATH is provided by PyInstaller (folder containing this spec).
ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))
sys.path.insert(0, ROOT)
from version import __version__  # noqa: E402  (single source of truth)

APP_NAME = "SmartShop-POS-%s" % __version__

# Data shipped beside the exe. Only paths that exist in the repo.
# NOTE: database/smartshop.db is deliberately NOT bundled: a fresh shop
# must start with its own database (created on first run), never with a
# developer/test database containing other people's data.
_datas_candidates = [
    (os.path.join(ROOT, "config"), "config"),
    (os.path.join(ROOT, "assets"), "assets"),
    (os.path.join(ROOT, "database", "migrations"),
     os.path.join("database", "migrations")),
    (os.path.join(ROOT, "docs"), "docs"),
]
# Only bundle paths that actually exist in this checkout. A fresh clone
# has no assets/ (it holds only empty folders, which git does not track),
# and PyInstaller aborts the whole build on a missing datas path.
datas = [(src, dst) for src, dst in _datas_candidates
         if os.path.exists(src)]

hiddenimports = [
    "tkinter",
    "tkinter.ttk",
    "tkinter.messagebox",
    "tkinter.filedialog",
    "sqlite3",
    "bcrypt",
    "openpyxl",
    "jwt",
    "flask",
    "flask_cors",
    "dotenv",
    "requests",
]

a = Analysis(
    [os.path.join(ROOT, "main.py")],
    pathex=[ROOT],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "test_step1_honesty"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,  # onedir: binaries go in COLLECT below
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,  # UPX off: fewer antivirus false positives on shop PCs
    console=False,  # windowed desktop app, no console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    # No .ico exists in the repo yet (assets/icons/ is empty); add one and
    # set icon=os.path.join(ROOT, "assets", "icons", "smartshop.ico").
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)
