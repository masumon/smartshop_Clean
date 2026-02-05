#!/usr/bin/env python3
"""
SmartShop POS - Main Entry Point
প্রযোজনীয় নিরাপত্তা ফিক্স সহ
"""
import sys
import os
import logging

# Add current directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ================================
# SECURITY: Setup Logging Before Anything
# ================================
def setup_logging():
    """Logging সেটআপ করুন"""
    import settings
    from pathlib import Path

    # Create logs directory
    log_dir = Path(settings.LOGS_DIR)
    log_dir.mkdir(parents=True, exist_ok=True)

    # Configure logging
    logging.basicConfig(
        level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
        format=settings.LOG_FORMAT,
        handlers=[
            logging.FileHandler(settings.LOG_FILE),
            logging.StreamHandler()
        ]
    )

    logger = logging.getLogger(__name__)
    logger.info(f"✓ SmartShop POS v{settings.APP_VERSION} - Starting in {settings.ENVIRONMENT} mode")
    return logger

logger = setup_logging()

def validate_environment():
    """Environment validation করুন"""
    import settings

    logger.info("🔍 Validating environment configuration...")

    # Check if production mode and DEBUG is off
    if settings.is_production():
        if settings.DEBUG_MODE:
            logger.error("❌ CRITICAL: DEBUG_MODE cannot be enabled in production!")
            sys.exit(1)
        logger.info("✓ Production mode detected - Debug mode disabled")

    # Check database path
    if not settings.DATABASE_PATH.parent.exists():
        settings.DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
        logger.info(f"✓ Created database directory: {settings.DATABASE_PATH.parent}")

    logger.info("✓ Environment validation passed")

def show_dashboard_selection():
    """ড্যাশবোর্ড নির্বাচন উইন্ডো (Simplified)"""
    import tkinter as tk

    selection_root = tk.Tk()
    selection_root.title("SmartShop POS - Select Dashboard")
    selection_root.geometry("400x300")
    selection_root.resizable(False, False)

    # Center window
    try:
        selection_root.eval('tk::PlaceWindow . center')
    except:
        pass

    # Title
    tk.Label(
        selection_root,
        text="SmartShop POS",
        font=("Arial", 18, "bold"),
        fg="#3b82f6"
    ).pack(pady=20)

    tk.Label(
        selection_root,
        text="Select a Dashboard",
        font=("Arial", 11),
        fg="#666"
    ).pack(pady=5)

    selected_dashboard = {"value": "professional"}  # Default

    def select_dashboard(dashboard_type):
        selected_dashboard["value"] = dashboard_type
        selection_root.destroy()

    buttons_frame = tk.Frame(selection_root)
    buttons_frame.pack(pady=20)

    # Professional Dashboard (Default)
    tk.Button(
        buttons_frame,
        text="Professional Dashboard",
        command=lambda: select_dashboard("professional"),
        font=("Arial", 11, "bold"),
        bg="#3b82f6",
        fg="white",
        width=25,
        pady=10,
        relief=tk.FLAT
    ).pack(pady=5)

    # Analytics Dashboard
    tk.Button(
        buttons_frame,
        text="Analytics Dashboard",
        command=lambda: select_dashboard("analytics"),
        font=("Arial", 11),
        bg="#f59e0b",
        fg="white",
        width=25,
        pady=10,
        relief=tk.FLAT
    ).pack(pady=5)

    selection_root.mainloop()
    return selected_dashboard["value"]

def main():
    """Main entry point - Production Ready"""
    try:
        # Step 1: Validate environment
        validate_environment()

        # Step 2: Import settings after validation
        import settings

        # Step 3: Import UI modules
        logger.info("📦 Loading UI modules...")
        from ui.ui_login import LoginWindow
        from ui.ui_professional_dashboard_v2 import ProfessionalDashboard
        from ui.ui_analytics_dashboard_v2 import ProfessionalAnalyticsDashboard
        import tkinter as tk

        # Step 4: Show login window
        logger.info("🔐 Starting login process...")
        print("\n" + "="*50)
        print("  SmartShop POS - Login")
        print("="*50)
        login_window = LoginWindow()
        user = login_window.run()

        # Step 5: If login successful, show main window
        if user:
            logger.info(f"✓ Login successful! User: {user.get('username', 'Unknown')}")
            print(f"\n✓ Login successful! Welcome {user.get('full_name', 'User')}\n")

            # ড্যাশবোর্ড নির্বাচন
            logger.info("📊 Showing dashboard selection...")
            dashboard_type = show_dashboard_selection()
            logger.info(f"✓ Selected dashboard: {dashboard_type}")

            # Create main window with selected dashboard
            root = tk.Tk()

            try:
                if dashboard_type == "analytics":
                    logger.info("📈 Loading Analytics Dashboard...")
                    app = ProfessionalAnalyticsDashboard(root, user)
                else:
                    # Default to professional dashboard
                    logger.info("📊 Loading Professional Dashboard...")
                    app = ProfessionalDashboard(root, user)

                logger.info("✓ Dashboard loaded successfully")
                root.mainloop()

            except Exception as e:
                logger.error(f"❌ Error loading dashboard: {e}", exc_info=True)
                raise

        else:
            logger.warning("⚠️  Login cancelled by user")
            print("❌ Login cancelled")

    except ImportError as e:
        logger.error(f"❌ Import Error: {e}", exc_info=True)
        print(f"\n❌ IMPORT ERROR: {e}")
        print("Please ensure all required packages are installed:")
        print("  pip install -r requirements.txt")
        sys.exit(1)

    except ValueError as e:
        logger.error(f"❌ Configuration Error: {e}", exc_info=True)
        print(f"\n❌ CONFIGURATION ERROR: {e}")
        print("Please check your .env file or environment variables")
        sys.exit(1)

    except Exception as e:
        logger.error(f"❌ Unexpected Error: {e}", exc_info=True)
        print(f"\n❌ UNEXPECTED ERROR: {e}")
        print("\nPlease check the log file for more details:")
        print(f"  {os.path.abspath('logs/error.log')}")

        if not settings.is_production():
            print("\nDebug traceback:")
            import traceback
            traceback.print_exc()

        sys.exit(1)

    finally:
        # Cleanup
        from db import get_db
        try:
            db = get_db()
            if db:
                db.close()
                logger.info("✓ Database connection closed")
        except:
            pass

if __name__ == '__main__':
    main()
