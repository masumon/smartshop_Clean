"""SmartShop POS - Backup integrity checks (Step 6).

Pure helpers: no settings/db imports, so they can be used from tests and
from any module without touching the live database.

A backup is only "valid" when ALL of these hold:
  * the file exists and is not empty,
  * the first 16 bytes are the SQLite header (``SQLite format 3\\0``),
  * it opens read-only as SQLite, and
  * ``PRAGMA integrity_check`` returns exactly ``ok``.

Anything else is corrupt and must never be restored over the live DB.
"""
import sqlite3
from pathlib import Path

SQLITE_HEADER = b"SQLite format 3\x00"


def verify_backup(path):
    """Check one backup file. Never raises; returns a result dict.

    Returns ``{'valid': bool, 'reason': str, 'size_bytes': int,
    'integrity': str | None}``. ``reason`` is '' when valid, otherwise a
    short human-readable (Bangla + English) explanation of what is wrong.
    """
    path = Path(path)
    if not path.exists():
        return {'valid': False, 'reason': 'ফাইল পাওয়া যায়নি / file not found',
                'size_bytes': 0, 'integrity': None}
    if not path.is_file():
        return {'valid': False, 'reason': 'ফাইল নয় / not a file',
                'size_bytes': 0, 'integrity': None}
    try:
        size = path.stat().st_size
    except OSError as e:
        return {'valid': False, 'reason': f'ফাইল পড়া যায়নি / unreadable: {e}',
                'size_bytes': 0, 'integrity': None}
    if size <= 0:
        return {'valid': False, 'reason': 'ফাইল খালি / file is empty',
                'size_bytes': 0, 'integrity': None}
    try:
        with open(path, 'rb') as handle:
            header = handle.read(len(SQLITE_HEADER))
    except OSError as e:
        return {'valid': False, 'reason': f'ফাইল পড়া যায়নি / unreadable: {e}',
                'size_bytes': size, 'integrity': None}
    if header != SQLITE_HEADER:
        return {'valid': False,
                'reason': 'SQLite ফাইল নয় / not a SQLite database file',
                'size_bytes': size, 'integrity': None}
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10.0)
        try:
            row = conn.execute("PRAGMA integrity_check").fetchone()
        finally:
            conn.close()
    except sqlite3.Error as e:
        return {'valid': False,
                'reason': f'খোলা যায়নি / cannot open as SQLite: {e}',
                'size_bytes': size, 'integrity': None}
    integrity = row[0] if row else None
    if integrity != 'ok':
        return {'valid': False,
                'reason': f'ডাটাবেস নষ্ট / integrity check failed: {integrity}',
                'size_bytes': size, 'integrity': integrity}
    return {'valid': True, 'reason': '', 'size_bytes': size, 'integrity': 'ok'}


def copy_database(source_path, dest_path):
    """Copy one SQLite database file to another with the SQLite online
    backup API (``Connection.backup``).

    Unlike a raw file copy this is safe while the source database is open
    and in WAL mode: committed data in the WAL is included, and the copy
    is a consistent snapshot. ``dest_path`` is overwritten. Raises
    ``sqlite3.Error`` / ``OSError`` on failure; the caller decides what
    "failure" means and must never log it as success.
    """
    source_path = Path(source_path)
    dest_path = Path(dest_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(f"file:{source_path}?mode=ro", uri=True,
                             timeout=30.0)
    try:
        dest = sqlite3.connect(str(dest_path), timeout=30.0)
        try:
            source.backup(dest)
        finally:
            dest.close()
    finally:
        source.close()
    return dest_path
