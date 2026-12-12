#!/usr/bin/env python3
"""
SmartShop POS - Main Entry Point
প্রযোজনীয় নিরাপত্তা ফিক্স সহ

This is THE single entry point for the desktop application.
desktop_app.py and APP_INTEGRATION.py delegate to main() here instead of
running their own separate login/dashboard flow, so there is exactly one
startup path. Their screens/classes remain available for reuse.
"""
import sys
import os
import logging

# Add current directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from version import __version__  # noqa: E402  (single source of truth)

__all__ = ["main", "launch", "setup_logging", "validate_environment",
           "show_dashboard_selection", "ensure_desktop_secrets", "__version__"]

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

# Importing this module must stay side-effect free (no GUI, no settings /
# secret loading, no log files) so it can be imported headlessly for tests
# and by the delegating launchers. setup_logging() runs inside main().
logger = logging.getLogger(__name__)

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
    """ড্যাশবোর্ড নির্বাচন উইন্ডো — Bangla-first, theme-aware, keyboard
    1 = Professional, 2 = Analytics, Enter = Professional (default).

    Kept defined/exported for reuse and tests, but NOT called by the
    main login flow any more: login opens the full Professional
    dashboard directly so no feature looks missing."""
    import tkinter as tk

    from ui.ui_theme import (apply_ttk_theme, clamped_geometry,
                             load_theme_preference, palette_for)
    theme_name = load_theme_preference()
    palette = palette_for(theme_name)

    selection_root = tk.Tk()
    selection_root.title(f"SmartShop POS v{__version__} - ড্যাশবোর্ড বেছে নিন")
    apply_ttk_theme(selection_root, theme_name)
    width, height = clamped_geometry(
        selection_root.winfo_screenwidth(),
        selection_root.winfo_screenheight(), 460, 380,
        min_w=380, min_h=320)
    selection_root.geometry(f"{width}x{height}")
    selection_root.minsize(min(380, width), min(320, height))
    selection_root.configure(bg=palette['main_bg'])
    try:
        selection_root.eval('tk::PlaceWindow . center')
    except Exception:
        pass

    tk.Label(
        selection_root, text="🏪 SmartShop POS",
        font=("Arial", 20, "bold"), fg=palette['primary'],
        bg=palette['main_bg'],
    ).pack(pady=(24, 4))
    tk.Label(
        selection_root,
        text="কোন ড্যাশবোর্ড খুলবেন? (Select a Dashboard)",
        font=("Arial", 12), fg=palette['text_dark'],
        bg=palette['main_bg'],
    ).pack(pady=5)

    selected_dashboard = {"value": "professional"}  # Default

    def select_dashboard(dashboard_type):
        selected_dashboard["value"] = dashboard_type
        selection_root.destroy()

    buttons_frame = tk.Frame(selection_root, bg=palette['main_bg'])
    buttons_frame.pack(pady=20, fill=tk.X, padx=40)

    # Professional Dashboard (Default) — big touch target.
    professional_btn = tk.Button(
        buttons_frame,
        text="🏠 প্রফেশনাল ড্যাশবোর্ড (Professional)  [1]",
        command=lambda: select_dashboard("professional"),
        font=("Arial", 13, "bold"), bg=palette['primary'],
        fg=palette['primary_text'], pady=14, relief=tk.FLAT,
        cursor="hand2",
    )
    professional_btn.pack(fill=tk.X, pady=6)

    # Analytics Dashboard
    tk.Button(
        buttons_frame,
        text="📊 অ্যানালিটিক্স ড্যাশবোর্ড (Analytics)  [2]",
        command=lambda: select_dashboard("analytics"),
        font=("Arial", 13, "bold"), bg=palette['warning'],
        fg="#1e293b", pady=14, relief=tk.FLAT, cursor="hand2",
    ).pack(fill=tk.X, pady=6)

    tk.Label(
        selection_root,
        text="কীবোর্ড: 1 / 2 চাপুন, অথবা Enter = প্রফেশনাল",
        font=("Arial", 10), fg=palette['text_light'],
        bg=palette['main_bg'],
    ).pack(pady=8)

    selection_root.bind('<Key-1>', lambda e: select_dashboard("professional"))
    selection_root.bind('<Key-2>', lambda e: select_dashboard("analytics"))
    selection_root.bind('<Return>', lambda e: select_dashboard("professional"))
    professional_btn.focus_set()

    selection_root.mainloop()
    return selected_dashboard["value"]

def ensure_desktop_secrets(base_dir=None):
    """Frozen desktop build: create this shop's own local secrets once.

    settings.py fails closed in production without strong API/JWT
    secrets (correct for a server). A shop PC installing the EXE has
    no environment variables, so on first run we generate random
    per-install secrets, store them in config/local_secrets.json
    beside the exe, and reuse them afterwards. Never a known/default
    secret; a non-frozen (server/source) run is untouched.
    Returns the secrets file path.
    """
    import json
    import secrets as _secrets
    from pathlib import Path

    if base_dir is None:
        base_dir = Path(sys.executable).resolve().parent
    config_dir = Path(base_dir) / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    secrets_file = config_dir / "local_secrets.json"
    stored = {}
    if secrets_file.exists():
        try:
            stored = json.loads(secrets_file.read_text(encoding="utf-8"))
        except Exception:
            stored = {}
    changed = False
    for key in ("API_SECRET_KEY", "JWT_SECRET_KEY"):
        value = os.getenv(key, "") or stored.get(key, "")
        if len(value) < 32:
            value = _secrets.token_urlsafe(48)
            stored[key] = value
            changed = True
        os.environ[key] = value
    if changed:
        secrets_file.write_text(json.dumps(stored), encoding="utf-8")
        try:
            os.chmod(secrets_file, 0o600)
        except Exception:
            pass
    return secrets_file


def main():
    """Main entry point - Production Ready (the one desktop entry point)."""
    settings = None
    try:
        # Installed EXE: per-shop local secrets before settings loads,
        # so a fresh install opens with zero manual configuration.
        if getattr(sys, "frozen", False):
            ensure_desktop_secrets()

        # Step 0: Logging first (also loads settings)
        setup_logging()

        # Step 1: Validate environment
        validate_environment()

        # Step 2: Import settings after validation
        import settings

        # Step 3: Import UI modules
        logger.info("📦 Loading UI modules...")
        from ui.ui_login import LoginWindow
        from ui.ui_professional_dashboard_v2 import ProfessionalDashboard
        # ProfessionalAnalyticsDashboard stays importable from
        # ui.ui_analytics_dashboard_v2 (nothing dropped); it is just no
        # longer a login-time choice — see below.
        import tkinter as tk

        # Step 3.5: First run on a fresh shop database - the owner
        # creates the first Admin account (no demo/default password).
        from core.first_run import needs_first_run_setup
        if needs_first_run_setup():
            logger.info("🆕 First run: showing Admin setup window...")
            from ui.ui_first_run import run_first_run_setup
            if not run_first_run_setup():
                logger.warning("⚠️  First-run setup cancelled by user")
                print("❌ Setup cancelled")
                return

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

            # Step 6/8: start the daily auto-backup scheduler once,
            # right after login. Guarded: backup trouble must never
            # block the shop from opening.
            try:
                from backup_module.scheduler import ensure_auto_backup_started
                ensure_auto_backup_started()
            except Exception as backup_error:
                logger.warning(f"Auto-backup scheduler not started: {backup_error}")

            # Step 10 wiring: drain the offline external-action queue
            # (SMS/email/AI/cloud-backup/payment-check) in the
            # background. Non-blocking daemon thread; unconfigured
            # providers stay honestly connection_pending in the queue.
            try:
                from notification_module.external_queue import (
                    start_queue_drainer)
                start_queue_drainer()
            except Exception as queue_error:
                logger.warning(f"External queue drainer not started: {queue_error}")

            # Login goes STRAIGHT to the full Professional dashboard.
            # The old dashboard-selection window confused the owner:
            # picking Analytics showed only a few menu items and looked
            # like the app had no features. show_dashboard_selection()
            # stays defined/exported for reuse, but the main flow does
            # not call it. (Analytics reachability from inside the
            # Professional dashboard is handled there, not here.)
            # LoginWindow owned (and already destroyed) its own root,
            # so this fresh root is never destroyed under the
            # dashboard - login -> dashboard cannot lose its window.
            root = tk.Tk()

            try:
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

        if settings is None or not settings.is_production():
            print("\nDebug traceback:")
            import traceback
            traceback.print_exc()

        sys.exit(1)

    finally:
        # Cleanup (never let cleanup mask the real result/error)
        try:
            from db import get_db
            db = get_db()
            if db:
                db.close()
                logger.info("✓ Database connection closed")
        except Exception:
            pass


def launch():
    """Shared launcher used by desktop_app.py / APP_INTEGRATION.py.

    Delegates to main() so every desktop path runs the identical
    login -> Professional dashboard flow (no selection window).
    """
    return main()


if __name__ == '__main__':
    main()
