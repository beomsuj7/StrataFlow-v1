"""
WebSocket Message Handlers
Helper functions for broadcasting WebSocket messages
"""
from typing import Dict, Any, List, Optional
from decimal import Decimal
from datetime import datetime, timezone
import asyncio

from shared.core.logger import get_logger
from app.infrastructure.messaging import get_websocket_manager
from shared.core.timezone import KST

logger = get_logger(__name__)


class WebSocketBroadcaster:
    """Handles broadcasting of WebSocket messages to clients"""
    
    def __init__(self):
        self.ws_manager = get_websocket_manager()
    
    async def broadcast_price_update(
        self,
        symbol: str,
        price: float,
        change: float,
        change_percent: float,
        volume: int,
        room: str = "market_data"
    ):
        """
        Broadcast price update to all clients in room
        
        Args:
            symbol: Stock symbol
            price: Current price
            change: Price change
            change_percent: Price change percentage
            volume: Trading volume
            room: WebSocket room to broadcast to
        """
        message = {
            "type": "price_update",
            "symbol": symbol,
            "data": {
                "current_price": price,
                "change_amount": change,
                "change_percent": change_percent,
                "volume": volume,
            },
            "timestamp": datetime.now(KST).isoformat()
        }
        
        await self.ws_manager.broadcast_to_room(room, message)
        logger.debug("Price update broadcasted", symbol=symbol, price=price)
    
    async def broadcast_order_update(
        self,
        order_data: Dict[str, Any],
        room: str = "orders"
    ):
        """
        Broadcast order update to clients
        
        Args:
            order_data: Order information
            room: WebSocket room to broadcast to
        """
        message = {
            "type": "order_update",
            "order": {
                "id": order_data.get("id"),
                "symbol": order_data.get("symbol"),
                "side": order_data.get("side"),
                "type": order_data.get("order_type"),
                "quantity": order_data.get("quantity"),
                "filledQuantity": order_data.get("filled_quantity", 0),
                "price": float(order_data.get("price") or 0),
                "status": order_data.get("status"),
                "timestamp": datetime.now(KST).isoformat()
            }
        }
        
        await self.ws_manager.broadcast_to_room(room, message)
        logger.debug("Order update broadcasted", order_id=order_data.get("id"))
    
    async def broadcast_position_update(
        self,
        position_data: Dict[str, Any],
        room: str = "positions"
    ):
        """
        Broadcast position update to clients
        
        Args:
            position_data: Position information
            room: WebSocket room to broadcast to
        """
        message = {
            "type": "position_update",
            "position": {
                "symbol": position_data.get("symbol"),
                "quantity": position_data.get("quantity"),
                "averagePrice": float(position_data.get("average_price") or 0),
                "currentPrice": float(position_data.get("current_price") or 0),
                "unrealizedPnL": float(position_data.get("unrealized_pnl") or 0),
                "unrealizedPnLPercent": float(position_data.get("unrealized_pnl_percent") or 0),
                "marketValue": float(position_data.get("market_value") or 0),
                "timestamp": datetime.now(KST).isoformat()
            }
        }
        
        await self.ws_manager.broadcast_to_room(room, message)
        logger.debug("Position update broadcasted", symbol=position_data.get("symbol"))
    
    async def broadcast_trade_execution(
        self,
        trade_data: Dict[str, Any],
        room: str = "market_data"
    ):
        """
        Broadcast trade execution to clients
        
        Args:
            trade_data: Trade information
            room: WebSocket room to broadcast to
        """
        message = {
            "type": "trade_execution",
            "trade": {
                "id": trade_data.get("id"),
                "orderId": trade_data.get("order_id"),
                "symbol": trade_data.get("symbol"),
                "side": trade_data.get("side"),
                "quantity": trade_data.get("quantity"),
                "price": float(trade_data.get("price") or 0),
                "amount": float(trade_data.get("amount") or 0),
                "fee": float(trade_data.get("fee") or 0),
                "timestamp": datetime.now(KST).isoformat()
            }
        }
        
        await self.ws_manager.broadcast_to_room(room, message)
        logger.debug("Trade execution broadcasted", trade_id=trade_data.get("id"))
    
    async def broadcast_account_update(
        self,
        account_data: Dict[str, Any],
        room: str = "account"
    ):
        """
        Broadcast account balance update to clients
        
        Args:
            account_data: Account information
            room: WebSocket room to broadcast to
        """
        message = {
            "type": "account_update",
            "account": {
                "totalAssets": float(account_data.get("total_assets") or 0),
                "availableCash": float(account_data.get("available_cash") or 0),
                "purchasedAmount": float(account_data.get("purchased_amount") or 0),
                "evaluationAmount": float(account_data.get("evaluation_amount") or 0),
                "profitLoss": float(account_data.get("profit_loss") or 0),
                "profitLossPercent": float(account_data.get("profit_loss_percent") or 0),
                "timestamp": datetime.now(KST).isoformat()
            }
        }
        
        await self.ws_manager.broadcast_to_room(room, message)
        logger.debug("Account update broadcasted")
    
    async def broadcast_system_notification(
        self,
        notification_type: str,
        message_text: str,
        level: str = "info",
        room: str = "system_alerts"
    ):
        """
        Broadcast system notification to clients
        
        Args:
            notification_type: Type of notification
            message_text: Notification message
            level: Notification level (info, warning, error)
            room: WebSocket room to broadcast to
        """
        message = {
            "type": "system_notification",
            "notification": {
                "type": notification_type,
                "message": message_text,
                "level": level,
                "timestamp": datetime.now(KST).isoformat()
            }
        }
        
        await self.ws_manager.broadcast_to_room(room, message)
        logger.debug("System notification broadcasted", type=notification_type)


# Singleton instance
_broadcaster: Optional[WebSocketBroadcaster] = None


def get_websocket_broadcaster() -> WebSocketBroadcaster:
    """Get WebSocket broadcaster singleton"""
    global _broadcaster
    if _broadcaster is None:
        _broadcaster = WebSocketBroadcaster()
    return _broadcaster
