"""SmartShop POS - Service Management.

Thin compatibility layer: the real implementation lives in
service.service (one ServiceManager, one ``services`` table). This
module re-exports it so older imports keep working.
"""
from service.service import ServiceManager, get_service_manager

__all__ = ["ServiceManager", "get_service_manager"]
