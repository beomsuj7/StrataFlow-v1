"""
WebSocket Connection Manager with Redis Pub/Sub
Handles WebSocket connections and broadcasts messages across multiple server instances
"""
import asyncio
from typing import Dict, Set, Optional
from fastapi import WebSocket, WebSocketDisconnect
import json

from app.infrastructure.messaging.redis_pubsub import get_pubsub_manager
from app.infrastructure.messaging.replay_buffer import get_replay_buffer
from shared.core.logger import get_logger

logger = get_logger(__name__)


class WebSocketManager:
    """
    Manages WebSocket connections and message broadcasting
    
    Features:
    - Connection lifecycle management
    - Room-based broadcasting (channel isolation)
    - Redis Pub/Sub integration for horizontal scaling
    - Automatic reconnection handling
    
    Usage:
        manager = WebSocketManager()
        await manager.connect_websocket(websocket, client_id="user123", room="market_data")
        await manager.broadcast_to_room("market_data", {"type": "price_update", ...})
        await manager.disconnect_websocket(websocket)
    """
    
    def __init__(self, max_connections_per_room: int = 200):
        # Active connections: {room: {websocket}}
        self.active_connections: Dict[str, Set[WebSocket]] = {}
        
        # WebSocket metadata: {websocket: {"client_id": str, "room": str}}
        self.connection_metadata: Dict[WebSocket, Dict[str, str]] = {}
        
        # Redis Pub/Sub manager
        self.pubsub_manager = get_pubsub_manager()
        
        # Subscribed rooms (to avoid duplicate subscriptions)
        self.subscribed_rooms: Set[str] = set()

        # Replay buffer for catch-up on reconnect
        self.replay_buffer = get_replay_buffer()

        # Connection limits
        self._max_connections_per_room = max_connections_per_room
    
    async def connect_websocket(
        self,
        websocket: WebSocket,
        client_id: str,
        room: str = "default"
    ) -> None:
        """
        Accept WebSocket connection and add to room
        
        Args:
            websocket: FastAPI WebSocket instance
            client_id: Unique client identifier
            room: Room/channel to join (e.g., "market_data", "order_updates")
        """
        # Note: websocket.accept() is called by the route handler before this method
        
        # Initialize room if not exists
        if room not in self.active_connections:
            self.active_connections[room] = set()

        # Enforce per-room connection limit
        if len(self.active_connections[room]) >= self._max_connections_per_room:
            logger.warning(
                "WebSocket connection REJECTED -- room %s at capacity (%d)",
                room,
                self._max_connections_per_room,
            )
            await websocket.close(code=1013, reason="Room at maximum capacity")
            return
        
        # Add connection to room
        self.active_connections[room].add(websocket)
        
        # Store metadata
        self.connection_metadata[websocket] = {
            "client_id": client_id,
            "room": room
        }
        
        # Subscribe to Redis channel for this room (if not already subscribed)
        if room not in self.subscribed_rooms:
            await self._subscribe_to_room(room)
        
        logger.info(
            "WebSocket connected",
            client_id=client_id,
            room=room,
            total_connections=len(self.active_connections[room])
        )
    
    async def disconnect_websocket(self, websocket: WebSocket) -> None:
        """
        Remove WebSocket connection and cleanup
        
        Args:
            websocket: FastAPI WebSocket instance
        """
        metadata = self.connection_metadata.get(websocket)
        
        if not metadata:
            return
        
        room = metadata["room"]
        client_id = metadata["client_id"]
        
        # Remove from room
        if room in self.active_connections:
            self.active_connections[room].discard(websocket)
            
            # Clean up empty room
            if not self.active_connections[room]:
                del self.active_connections[room]
                # Optionally unsubscribe from Redis if no more local connections
                # await self._unsubscribe_from_room(room)
        
        # Remove metadata
        del self.connection_metadata[websocket]
        
        logger.info(
            "WebSocket disconnected",
            client_id=client_id,
            room=room,
            remaining_connections=len(self.active_connections.get(room, []))
        )
    
    async def send_personal_message(
        self,
        message: Dict,
        websocket: WebSocket
    ) -> bool:
        """
        Send message to specific WebSocket connection
        
        Args:
            message: Message dict to send (will be JSON serialized)
            websocket: Target WebSocket instance
        """
        try:
            await websocket.send_json(message)
            return True
        except Exception as e:
            error_str = str(e).lower()
            if not error_str or any(kw in error_str for kw in (
                "disconnect", "closed", "close", "websocket.send",
                "not connected", "accept", "shutdown",
            )):
                logger.debug("WebSocket send failed (connection lost): %s", e)
            else:
                logger.warning("Failed to send personal message: %s", e)
            return False
    
    async def broadcast_to_room(
        self,
        room: str,
        message: Dict,
        exclude_websocket: Optional[WebSocket] = None
    ) -> None:
        """
        Broadcast message to all connections in a room (via Redis Pub/Sub)
        
        This publishes to Redis, which then distributes to ALL server instances.
        Each instance forwards to its local WebSocket connections.
        
        Args:
            room: Room name to broadcast to
            message: Message dict to broadcast
            exclude_websocket: Optional websocket to exclude from broadcast
        """
        # Publish to Redis Pub/Sub
        # This ensures ALL server instances receive and forward the message
        try:
            # Record in replay buffer before publishing
            self.replay_buffer.push(room, message)

            await self.pubsub_manager.publish(
                channel=f"websocket:{room}",
                message=message
            )
            
            logger.debug("Broadcasted to room via Redis: %s", room)
        
        except Exception as e:
            logger.error("Failed to broadcast via Redis: %s", e)
            # Fallback to local broadcast only
            await self._broadcast_locally(room, message, exclude_websocket)
    
    async def _broadcast_locally(
        self,
        room: str,
        message: Dict,
        exclude_websocket: Optional[WebSocket] = None
    ) -> None:
        """
        Broadcast message to local WebSocket connections only
        
        This is called by the Redis Pub/Sub callback to forward messages
        to this instance's connected clients.
        
        Args:
            room: Room name
            message: Message dict
            exclude_websocket: Optional websocket to exclude
        """
        if room not in self.active_connections:
            return
        
        # Get all connections in this room
        connections = list(self.active_connections[room])
        
        # Send to all except excluded
        disconnected = []
        for websocket in connections:
            if websocket == exclude_websocket:
                continue
            
            try:
                await websocket.send_json(message)
            
            except WebSocketDisconnect:
                disconnected.append(websocket)
            
            except Exception as e:
                logger.error("Error sending to WebSocket: %s", e)
                disconnected.append(websocket)
        
        # Cleanup disconnected sockets
        for ws in disconnected:
            await self.disconnect_websocket(ws)
    
    async def _subscribe_to_room(self, room: str) -> None:
        """
        Subscribe to Redis Pub/Sub channel for a room
        
        Args:
            room: Room name to subscribe to
        """
        if not self.pubsub_manager.is_connected:
            await self.pubsub_manager.connect()
        
        # Define callback for this room
        async def room_message_handler(channel: str, message: Dict):
            """Handler called when message received from Redis"""
            # Extract room name from channel
            # Channel format: "trading:websocket:{room}"
            room_name = channel.split(":")[-1].replace("websocket:", "")
            
            # Broadcast to local connections
            await self._broadcast_locally(room_name, message)
        
        # Subscribe to Redis channel
        await self.pubsub_manager.subscribe(
            channel=f"websocket:{room}",
            callback=room_message_handler
        )
        
        self.subscribed_rooms.add(room)
        logger.info("Subscribed to Redis channel for room: %s", room)
    
    def get_room_connections_count(self, room: str) -> int:
        """
        Get number of active connections in a room (local instance only)
        
        Args:
            room: Room name
        
        Returns:
            Connection count
        """
        return len(self.active_connections.get(room, set()))
    
    def get_total_connections_count(self) -> int:
        """
        Get total number of active connections (local instance only)
        
        Returns:
            Total connection count
        """
        return sum(len(connections) for connections in self.active_connections.values())

    async def replay_missed(
        self,
        websocket: WebSocket,
        room: str,
        since_seq: int,
    ) -> int:
        """
        Send buffered messages that the client missed since *since_seq*.

        Returns the number of messages replayed.
        """
        missed = self.replay_buffer.get_since(room, since_seq=since_seq)
        for msg in missed:
            try:
                await websocket.send_json(msg)
            except Exception:
                break
        return len(missed)


# ============================================================================
# SINGLETON INSTANCE
# ============================================================================

_websocket_manager: Optional[WebSocketManager] = None


def get_websocket_manager() -> WebSocketManager:
    """
    Get singleton WebSocket manager instance
    
    Returns:
        WebSocketManager instance
    """
    global _websocket_manager
    
    if _websocket_manager is None:
        _websocket_manager = WebSocketManager()
    
    return _websocket_manager
