"""
SmartShop POS - Dependency Injection Container
Global singleton pattern এর পরিবর্তে DI container
"""
import logging
from typing import Dict, Any, Callable, Optional, Type
import threading

logger = logging.getLogger(__name__)


class DIContainer:
    """
    Dependency Injection Container
    সেবা registration এবং resolution management করে

    Features:
    - Singleton lifecycle management
    - Transient instances
    - Lazy initialization
    - Thread-safe operations
    """

    def __init__(self):
        """Initialize DI container"""
        self._services: Dict[str, Any] = {}
        self._factories: Dict[str, Callable] = {}
        self._singletons: Dict[str, Any] = {}
        self._lock = threading.RLock()

    def register_singleton(self, name: str, factory: Callable) -> None:
        """
        সেবা register করো (Singleton - একটি instance সবার জন্য)

        Args:
            name: সেবার নাম
            factory: সেবা তৈরির ফাংশন
        """
        with self._lock:
            self._factories[name] = factory
            self._singletons[name] = None  # Lazy initialization
            logger.debug(f"Registered singleton: {name}")

    def register_transient(self, name: str, factory: Callable) -> None:
        """
        সেবা register করো (Transient - প্রতিবার নতুন instance)

        Args:
            name: সেবার নাম
            factory: সেবা তৈরির ফাংশন
        """
        with self._lock:
            self._factories[name] = factory
            logger.debug(f"Registered transient: {name}")

    def register_instance(self, name: str, instance: Any) -> None:
        """
        সরাসরি instance register করো

        Args:
            name: সেবার নাম
            instance: সেবা instance
        """
        with self._lock:
            self._singletons[name] = instance
            logger.debug(f"Registered instance: {name}")

    def resolve(self, name: str) -> Any:
        """
        সেবা resolve করো

        Args:
            name: সেবার নাম

        Returns:
            সেবা instance

        Raises:
            ValueError: যদি সেবা found না হয়
        """
        with self._lock:
            # Check if it's a singleton with already-created instance
            if name in self._singletons and self._singletons[name] is not None:
                return self._singletons[name]

            # Check if factory exists
            if name not in self._factories:
                raise ValueError(f"Service not registered: {name}")

            factory = self._factories[name]

            # Create instance
            try:
                instance = factory()
            except Exception as e:
                logger.error(f"Failed to resolve service '{name}': {e}")
                raise

            # Store if singleton
            if name in self._singletons:
                self._singletons[name] = instance

            return instance

    def has_service(self, name: str) -> bool:
        """
        যাচাই করো সেবা register আছে কিনা

        Args:
            name: সেবার নাম

        Returns:
            সত্য/মিথ্যা
        """
        with self._lock:
            return name in self._factories or name in self._singletons

    def clear(self) -> None:
        """সব সেবা clear করো (testing এর জন্য)"""
        with self._lock:
            self._services.clear()
            self._factories.clear()
            self._singletons.clear()
            logger.debug("DI container cleared")

    def get_registered_services(self) -> list:
        """Registered সেবার তালিকা পাও"""
        with self._lock:
            return list(set(list(self._factories.keys()) + list(self._singletons.keys())))


# Global container instance
_global_container: Optional[DIContainer] = None


def get_container() -> DIContainer:
    """
    Global DI container পাও

    Returns:
        DIContainer instance
    """
    global _global_container
    if _global_container is None:
        _global_container = DIContainer()
    return _global_container


def setup_container() -> DIContainer:
    """
    DI container setup করো (সেবা register করে)

    Returns:
        Configured DIContainer
    """
    container = get_container()

    try:
        # Database service
        from db import DatabaseManager
        container.register_singleton(
            'database',
            lambda: DatabaseManager()
        )
        logger.info("✓ Registered database service")

        # Authentication service
        from auth.login import LoginManager
        container.register_singleton(
            'auth',
            lambda: LoginManager(container.resolve('database'))
        )
        logger.info("✓ Registered authentication service")

        # Payment gateway service
        from payment_gateway.gateway_core import PaymentGateway
        container.register_singleton(
            'payment_gateway',
            lambda: PaymentGateway()
        )
        logger.info("✓ Registered payment gateway service")

    except Exception as e:
        logger.error(f"Failed to setup DI container: {e}")
        raise

    return container


def reset_container() -> None:
    """Container reset করো (testing এর জন্য)"""
    global _global_container
    if _global_container is not None:
        _global_container.clear()
    _global_container = None
    logger.debug("DI container reset")
