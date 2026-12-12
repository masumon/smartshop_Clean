#!/usr/bin/env python3
"""
SmartShop POS - Database Migration Runner
ডাটাবেস মাইগ্রেশন চালান

Idempotent: db.py's init_database() (schema_version, audit_log, missing
columns, lookup indexes) runs first and again last; SQL files in
database/migrations/ are then applied statement-by-statement, tolerating
"already exists"/"duplicate column" so re-runs succeed. Any other SQL error
counts as a failure. Safe to run repeatedly / non-interactively.
"""
import os
import sqlite3
import sys
from pathlib import Path

# Add current directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import settings

_TOLERATED = ("already exists", "duplicate column")


def _split_statements(sql_content):
    """Split SQL using sqlite3.complete_statement (handles ';' in strings)."""
    statements, buffer = [], ""
    for line in sql_content.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            if buffer.strip():
                statements.append(buffer.strip())
            buffer = ""
    if buffer.strip():
        statements.append(buffer.strip())
    # Drop comment-only fragments.
    result = []
    for statement in statements:
        code = "\n".join(
            ln for ln in statement.splitlines()
            if ln.strip() and not ln.strip().startswith("--")
        ).strip()
        if code:
            result.append(statement)
    return result


def run_migrations(db=None):
    """Run all database migrations. ``db`` is injectable for tests."""
    print("🚀 Starting SmartShop POS Database Migrations...")
    print("=" * 60)

    if db is None:
        from db import get_db_manager

        db = get_db_manager()
    # Canonical idempotent foundation first (also creates the base tables the
    # SQL files alter/index).
    db.init_database()

    migrations_dir = Path(settings.BASE_DIR) / "database" / "migrations"
    if not migrations_dir.exists():
        print("❌ Migrations directory not found!")
        return False

    # Step 7: online-schema migrations (``*_online.sql``) belong to the
    # separate online database (online_api/migrations/) and must NEVER
    # be applied to the local POS database.
    migration_files = sorted(
        f for f in migrations_dir.glob("v*.sql")
        if "_online" not in f.name
    )
    if not migration_files:
        print("⚠️  No migration files found!")
        return False

    print(f"\n📁 Found {len(migration_files)} migration file(s):")
    for mfile in migration_files:
        print(f"   - {mfile.name}")
    print("\n" + "=" * 60)
    print("🔄 Running migrations...\n")

    success_count = 0
    failed_count = 0
    for migration_file in migration_files:
        print(f"📝 Applying: {migration_file.name} ...", end=" ")
        try:
            sql_content = migration_file.read_text(encoding="utf-8")
            file_failed = False
            for statement in _split_statements(sql_content):
                try:
                    db.execute(statement)
                except Exception as stmt_error:
                    if any(t in str(stmt_error).lower() for t in _TOLERATED):
                        continue  # already applied: idempotent re-run
                    print(f"\n   ⚠️  Statement error: {str(stmt_error)[:100]}")
                    file_failed = True
            if file_failed:
                print("❌ Failed")
                failed_count += 1
            else:
                print("✅ Done")
                success_count += 1
        except Exception as e:
            print("❌ Failed")
            print(f"   Error: {str(e)}")
            failed_count += 1

    # Re-apply the foundation so schema_version/audit_log/indexes reflect the
    # final state even if a SQL file added tables/columns.
    db.init_database()

    print("\n" + "=" * 60)
    print("📊 Migration Summary:")
    print(f"   ✅ Success: {success_count}")
    print(f"   ❌ Failed:  {failed_count}")
    print("=" * 60)
    if failed_count == 0:
        print("\n🎉 All migrations completed successfully!")
        return True
    print(f"\n⚠️  {failed_count} migration(s) failed!")
    return False


def verify_tables(db=None):
    """Verify that all expected tables exist. Returns True iff none missing."""
    print("\n🔍 Verifying database tables...")
    print("=" * 60)
    if db is None:
        from db import get_db_manager

        db = get_db_manager()

    expected_tables = [
        "users", "roles", "products", "customers", "customer_groups",
        "sales", "sale_items", "quotations", "quotation_items",
        "services", "warranties", "warranty_claims", "expenses",
        "expense_categories", "sms_logs", "backup_logs",
        "payment_transactions", "notifications", "settings",
        "audit_log", "schema_version",
    ]
    result = db.fetch_all("""
        SELECT name FROM sqlite_master
        WHERE type='table' AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """)
    existing_tables = [row["name"] for row in result] if result else []

    print(f"\n📋 Found {len(existing_tables)} table(s) in database:")
    for table in existing_tables:
        status = "✅" if table in expected_tables else "ℹ️"
        print(f"   {status} {table}")

    missing = set(expected_tables) - set(existing_tables)
    if missing:
        print(f"\n⚠️  Missing {len(missing)} expected table(s):")
        for table in sorted(missing):
            print(f"   ❌ {table}")
    else:
        print("\n✅ All expected tables exist!")
    print("=" * 60)
    return not missing


def main():
    """Main function"""
    print("""
    ╔════════════════════════════════════════════════════════╗
    ║      SmartShop POS - Database Migration Tool          ║
    ║             ডাটাবেস মাইগ্রেশন টুল                     ║
    ╚════════════════════════════════════════════════════════╝
    """)
    success = run_migrations()
    verify_tables()
    if success:
        print("\n✅ Database is ready!")
        print("\n💡 You can now run the application using:")
        print("   python main.py")
    else:
        print("\n⚠️  Some migrations failed. Please check the errors above.")
    print("\n" + "=" * 60)
    if sys.stdin.isatty() and "--no-input" not in sys.argv:
        input("\nPress Enter to exit...")
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
