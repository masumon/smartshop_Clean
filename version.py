"""SmartShop POS - single source of truth for the application version.

Every module (settings, main, desktop_app, APP_INTEGRATION, API, ...)
must import the version from here instead of hard-coding its own copy,
so the whole application always reports one and the same version.
"""

__version__ = "5.0.0"

# Alias matching the name used across the codebase (settings.APP_VERSION).
APP_VERSION = __version__

__all__ = ["__version__", "APP_VERSION"]
