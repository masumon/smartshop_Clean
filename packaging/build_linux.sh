#!/usr/bin/env bash
# SmartShop POS - Linux build PROOF ONLY (Step 12).
# This produces a Linux binary to prove the spec/config is valid.
# It does NOT and CANNOT produce the Windows .exe for the shop PC.
# For the real .exe run packaging/build_windows.bat on Windows.
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m pip install -r requirements.txt
python3 -m pip install -r packaging/requirements-build.txt
python3 -m PyInstaller packaging/SmartShopPOS.spec --noconfirm --clean

BIN="$(find dist -maxdepth 2 -type f -name 'SmartShop-POS-*' | head -n 1)"
if [ -z "$BIN" ]; then
  echo "ERROR: no Linux binary found under dist/" >&2
  exit 1
fi
echo "Linux proof binary: $BIN"
sha256sum "$BIN"
echo "NOTE: this is NOT a Windows .exe. Windows proof is still pending."
