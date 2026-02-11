#!/usr/bin/env python3
"""
SmartShop POS - Database Migration Runner
ডাটাবেস মাইগ্রেশন চালান
"""
import sys
import os
from pathlib import Path

# Add current directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from db import get_db_manager
import settings


def run_migrations():
    """Run all database migrations"""
    print("🚀 Starting SmartShop POS Database Migrations...")
    print("=" * 60)

    db = get_db_manager()

    # Migration files directory
    migrations_dir = Path(settings.BASE_DIR) / "database" / "migrations"

    if not migrations_dir.exists():
        print("❌ Migrations directory not found!")
        return False

    # Get all migration files in order
    migration_files = sorted(migrations_dir.glob("v*.sql"))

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
            # Read SQL file
            with open(migration_file, 'r', encoding='utf-8') as f:
                sql_content = f.read()

            # Split into individual statements
            statements = [s.strip() for s in sql_content.split(';') if s.strip()]

            # Execute each statement
            for statement in statements:
                # Skip comments and empty lines
                if statement.startswith('--') or not statement:
                    continue

                try:
                    db.execute(statement)
                except Exception as stmt_error:
                    # Some statements might fail if already executed (like CREATE TABLE IF NOT EXISTS)
                    # We'll just log and continue
                    if "already exists" not in str(stmt_error).lower():
                        print(f"\n   ⚠️  Statement warning: {str(stmt_error)[:100]}")

            print("✅ Done")
            success_count += 1

        except Exception as e:
            print(f"❌ Failed")
            print(f"   Error: {str(e)}")
            failed_count += 1

    print("\n" + "=" * 60)
    print(f"📊 Migration Summary:")
    print(f"   ✅ Success: {success_count}")
    print(f"   ❌ Failed:  {failed_count}")
    print("=" * 60)

    if failed_count == 0:
        print("\n🎉 All migrations completed successfully!")
        return True
    else:
        print(f"\n⚠️  {failed_count} migration(s) failed!")
        return False


def verify_tables():
    """Verify that all tables exist"""
    print("\n🔍 Verifying database tables...")
    print("=" * 60)

    db = get_db_manager()

    # List of expected tables
    expected_tables = [
        'users', 'roles', 'products', 'customers', 'customer_groups',
        'sales', 'sale_items', 'quotations', 'quotation_items',
        'services', 'warranties', 'warranty_claims', 'expenses',
        'expense_categories', 'sms_logs', 'backup_logs',
        'payment_transactions', 'notifications', 'settings'
    ]

    # Get all tables
    result = db.fetch_all("""
        SELECT name FROM sqlite_master
        WHERE type='table' AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """)

    existing_tables = [row['name'] for row in result] if result else []

    print(f"\n📋 Found {len(existing_tables)} table(s) in database:")
    for table in existing_tables:
        status = "✅" if table in expected_tables else "ℹ️"
        print(f"   {status} {table}")

    # Check for missing tables
    missing = set(expected_tables) - set(existing_tables)
    if missing:
        print(f"\n⚠️  Missing {len(missing)} expected table(s):")
        for table in missing:
            print(f"   ❌ {table}")
    else:
        print(f"\n✅ All expected tables exist!")

    print("=" * 60)


def main():
    """Main function"""
    print("""
    ╔════════════════════════════════════════════════════════╗
    ║      SmartShop POS - Database Migration Tool          ║
    ║             ডাটাবেস মাইগ্রেশন টুল                     ║
    ╚════════════════════════════════════════════════════════╝
    """)

    # Run migrations
    success = run_migrations()

    # Verify tables
    verify_tables()

    if success:
        print("\n✅ Database is ready!")
        print("\n💡 You can now run the application using:")
        print("   python main.py")
    else:
        print("\n⚠️  Some migrations failed. Please check the errors above.")

    print("\n" + "=" * 60)
    input("\nPress Enter to exit...")


if __name__ == '__main__':
    main()
