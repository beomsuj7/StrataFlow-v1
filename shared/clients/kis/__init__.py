"""
KIS OpenAPI Package
Unified adapter for Korea Investment & Securities OpenAPI
"""
from shared.clients.kis.auth import KISAuthManager, get_auth_manager
from shared.clients.kis.client import KISAPIClient, get_client, close_client
from shared.clients.kis.endpoints.stock import StockEndpoints

__all__ = [
    "KISAuthManager",
    "get_auth_manager",
    "KISAPIClient",
    "get_client",
    "close_client",
    "StockEndpoints",
]
