"""
WebSocket API Router
Real-time data streaming via WebSocket with Redis Pub/Sub broadcasting
"""
from collections import deque
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query
from typing import Optional, Dict
import asyncio
import json
import dataclasses
import time as _time
from datetime import datetime, timezone

from app.infrastructure.messaging import get_websocket_manager, get_pubsub_manager
from app.infrastructure.security.jwt_auth import decode_token
from shared.core.logger import get_logger

from app.domain.entities.ws_connection import (
    ANONYMOUS_USERNAME,
    WS_CLOSE_POLICY_VIOLATION,
    validate_token,
    classify_client_message,
    transform_redis_market_data,
    build_price_update_envelope,
    build_connection_status,
    make_client_id,
)
from shared.core.timezone import KST
from app.application.services.ws_connection_service import SubscriptionRegistry
from app.api.dependencies import get_subscription_registry, _get_subscription_registry

logger = get_logger(__name__)

# -- Rate limiter ----------------------------------------------------
_WS_MAX_MSG_PER_SEC = 60  # max inbound messages per second per client


def _rate_limit_ok(timestamps: deque, window: float = 1.0) -> bool:
    """Return True if the client has NOT exceeded the rate limit.

    *timestamps* is a deque of monotonic times used as a sliding window.
    """
    now = _time.monotonic()
    while timestamps and now - timestamps[0] > window:
        timestamps.popleft()
    if len(timestamps) >= _WS_MAX_MSG_PER_SEC:
        return False
    timestamps.append(now)
    return True

router = APIRouter(prefix="/ws", tags=["WebSocket"])


def _validate_websocket_token(token: Optional[str], allow_anonymous: bool = True):
    """Thin wrapper delegating to the domain pure function."""
    return validate_token(
        token,
        allow_anonymous=allow_anonymous,
        decode_fn=decode_token,
    )


@router.websocket("/market-data")
async def websocket_market_data(
    websocket: WebSocket,
    token: Optional[str] = Query(None)
):
    """
    WebSocket endpoint for real-time market data streaming
    
    **URL**: `ws://localhost:28001/api/v1/ws/market-data?token=<jwt_token>`
    
    **Authentication**: Optional JWT token via query parameter
    
    **Message Types Received**:
    - `subscribe`: Subscribe to specific symbols
    - `unsubscribe`: Unsubscribe from symbols
    - `ping`: Keepalive ping
    
    **Message Types Sent**:
    - `price_update`: Real-time price updates
    - `order_update`: Order status changes
    - `error`: Error messages
    - `info`: Informational messages
    - `pong`: Keepalive response
    
    **Example Client** (JavaScript):
    ```javascript
    const ws = new WebSocket('ws://localhost:28001/api/v1/ws/market-data?token=<jwt>');
    
    ws.onopen = () => {
        ws.send(JSON.stringify({
            type: 'subscribe',
            symbols: ['005930', '000660']
        }));
    };
    
    ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        console.log('Received:', data);
    };
    ```
    
    **Example Client** (Python):
    ```python
    import websockets
    import json
    
    async with websockets.connect('ws://localhost:28001/api/v1/ws/market-data') as ws:
        await ws.send(json.dumps({'type': 'subscribe', 'symbols': ['005930']}))
        
        async for message in ws:
            data = json.loads(message)
            print(data)
    ```
    """
    client_id = None
    username = ANONYMOUS_USERNAME
    registry = _get_subscription_registry()
    ws_mgr = get_websocket_manager()
    
    try:
        # Validate JWT token (anonymous allowed for market data)
        validation = _validate_websocket_token(token, allow_anonymous=True)
        
        # If token is invalid (not just missing), reject connection
        if validation.should_reject:
            await websocket.accept()
            await websocket.send_json({
                "type": "error",
                "message": validation.error_message,
                "code": "INVALID_TOKEN"
            })
            await websocket.close(code=WS_CLOSE_POLICY_VIOLATION, reason="Invalid token")
            logger.debug(
                "Market-data WebSocket rejected",
                reason=validation.error_message
            )
            return
        
        username = validation.username
        client_id = make_client_id(username, id(websocket))
        
        # Accept WebSocket connection
        await websocket.accept()
        
        # Connect to WebSocket manager (room: market_data)
        await ws_mgr.connect_websocket(
            websocket=websocket,
            client_id=client_id,
            room="market_data"
        )
        
        logger.info(
            "WebSocket connected",
            client_id=client_id,
            username=username,
            room="market_data"
        )
        
        # Send welcome message (non-critical -- don't kill the connection on failure)
        try:
            await ws_mgr.send_personal_message(
                message={
                    "type": "info",
                    "message": f"Connected to market data stream as {username}",
                    "client_id": client_id,
                    "authenticated": username != ANONYMOUS_USERNAME
                },
                websocket=websocket
            )
        except Exception:
            logger.debug("Welcome message send failed (non-fatal)", client_id=client_id)
        
        # Listen for client messages
        _msg_times: deque = deque()
        while True:
            try:
                # Receive message from client
                data = await websocket.receive_text()
                if not _rate_limit_ok(_msg_times):
                    await websocket.close(code=1008, reason="Rate limit exceeded")
                    break
                raw = json.loads(data)
                classified = classify_client_message(raw)
                
                if classified.msg_type == "ping":
                    await ws_mgr.send_personal_message(
                        {"type": "pong", "timestamp": classified.timestamp},
                        websocket
                    )
                
                elif classified.msg_type == "subscribe":
                    symbols = classified.symbols
                    logger.info(f"Client {client_id} subscribed to: {symbols}")
                    
                    await registry.add_symbols(websocket, symbols)
                    
                    # Start Redis subscription task if not already running
                    existing_task = await registry.get_task(websocket)
                    if existing_task is None:
                        task = asyncio.create_task(
                            _redis_market_data_forwarder(websocket, client_id, registry)
                        )
                        await registry.set_task(websocket, task)
                    
                    await ws_mgr.send_personal_message(
                        {
                            "type": "info",
                            "message": f"Subscribed to {len(symbols)} symbols (awaiting real-time data from Redis)",
                            "symbols": symbols
                        },
                        websocket
                    )
                
                elif classified.msg_type == "unsubscribe":
                    symbols = classified.symbols
                    logger.info(f"Client {client_id} unsubscribed from: {symbols}")
                    await registry.remove_symbols(websocket, symbols)
                    
                    await ws_mgr.send_personal_message(
                        {
                            "type": "info",
                            "message": f"Unsubscribed from {len(symbols)} symbols",
                            "symbols": symbols
                        },
                        websocket
                    )
                
                elif classified.msg_type == "broadcast":
                    await ws_mgr.send_personal_message(
                        {
                            "type": "error",
                            "message": "일반 클라이언트는 브로드캐스트 권한이 없습니다"
                        },
                        websocket
                    )

                elif classified.msg_type == "replay":
                    # Client asks to catch up on missed messages since a sequence number
                    since_seq = raw.get("since_seq", 0)
                    replayed = await ws_mgr.replay_missed(
                        websocket, room="market_data", since_seq=since_seq
                    )
                    await ws_mgr.send_personal_message(
                        {
                            "type": "info",
                            "message": f"Replayed {replayed} missed messages",
                            "replayed": replayed,
                            "latest_seq": ws_mgr.replay_buffer.latest_seq("market_data"),
                        },
                        websocket,
                    )
                
                elif not classified.is_known:
                    await ws_mgr.send_personal_message(
                        {
                            "type": "error",
                            "message": f"Unknown message type: {classified.msg_type}"
                        },
                        websocket
                    )
            
            except json.JSONDecodeError:
                await ws_mgr.send_personal_message(
                    {"type": "error", "message": "잘못된 JSON 형식입니다"},
                    websocket
                )
            except WebSocketDisconnect as wsd_inner:
                logger.debug("WebSocket client disconnected in message loop", client_id=client_id, code=wsd_inner.code)
                break
            except Exception as msg_error:
                # Check if this is a disconnect-related error
                error_str = str(msg_error).lower()
                error_args = getattr(msg_error, "args", ())
                is_close_code = (
                    isinstance(error_args, tuple)
                    and len(error_args) > 0
                    and error_args[0] in (1000, 1001, 1005, 1006, 1012)
                )
                if any(kw in error_str for kw in (
                    "disconnect", "closed", "close", "receive",
                    "not connected", "accept", "shutdown",
                )) or is_close_code or not error_str:
                    logger.info("WebSocket client disconnected (detected in message loop)", client_id=client_id, error=error_str, close_args=str(error_args))
                    break
                logger.warning(
                    "Error processing WebSocket message",
                    client_id=client_id,
                    error=str(msg_error)
                )
                try:
                    await ws_mgr.send_personal_message(
                        {"type": "error", "message": "메시지 처리에 실패했습니다"},
                        websocket
                    )
                except Exception:
                    # If we can't even send an error, the connection is dead
                    break
    except WebSocketDisconnect as wsd:
        logger.info("WebSocket disconnected", client_id=client_id, username=username, close_code=getattr(wsd, 'code', None))
    
    except asyncio.CancelledError:
        logger.info("WebSocket handler cancelled", client_id=client_id)
    
    except Exception as e:
        logger.error(
            "WebSocket connection error",
            client_id=client_id,
            username=username,
            error=str(e),
            exc_info=True
        )
    
    finally:
        # Cleanup connection
        if client_id:
            # Cancel Redis subscription task via registry
            task = await registry.remove_client(websocket)
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            
            # Send close frame BEFORE disconnecting from manager
            try:
                await websocket.close(code=1000)
            except Exception:
                pass  # Already closed or connection lost
            
            await ws_mgr.disconnect_websocket(websocket)
            logger.debug("WebSocket cleanup completed", client_id=client_id)


@router.websocket("/orders")
async def websocket_orders(
    websocket: WebSocket,
    token: Optional[str] = Query(None)
):
    """
    WebSocket endpoint for real-time order updates
    
    **URL**: `ws://localhost:28001/api/v1/ws/orders?token=<jwt_token>`
    
    **Authentication**: Required JWT token with TRADE scope
    
    **Message Types**:
    - `order_created`: New order submitted
    - `order_filled`: Order executed
    - `order_cancelled`: Order cancelled
    - `order_rejected`: Order rejected by exchange
    """
    client_id = None
    username = None
    ws_mgr = get_websocket_manager()
    
    try:
        # Validate JWT token (authentication REQUIRED for orders)
        validation = _validate_websocket_token(token, allow_anonymous=False)
        
        # Reject if invalid or missing
        if not validation.is_valid or validation.should_reject:
            await websocket.accept()
            await websocket.send_json({
                "type": "error",
                "message": validation.error_message,
                "code": "AUTH_REQUIRED"
            })
            await websocket.close(code=WS_CLOSE_POLICY_VIOLATION, reason=validation.error_message)
            logger.debug(
                "Orders WebSocket rejected",
                reason=validation.error_message
            )
            return
        
        username = validation.username
        client_id = make_client_id(username, id(websocket))
        
        # Accept connection
        await websocket.accept()
        
        # Connect to orders room
        await ws_mgr.connect_websocket(
            websocket=websocket,
            client_id=client_id,
            room="orders"
        )
        
        logger.info(
            "Order WebSocket connected",
            client_id=client_id,
            username=username
        )
        
        # Send welcome message
        await ws_mgr.send_personal_message(
            {
                "type": "info",
                "message": "주문 업데이트 스트리밍 시작되었습니다",
                "client_id": client_id,
                "username": username
            },
            websocket
        )
        
        # Listen for messages
        _msg_times: deque = deque()
        while True:
            data = await websocket.receive_text()
            if not _rate_limit_ok(_msg_times):
                await websocket.close(code=1008, reason="Rate limit exceeded")
                break
            try:
                raw = json.loads(data)
            except json.JSONDecodeError:
                await ws_mgr.send_personal_message(
                    {"type": "error", "message": "잘못된 JSON 형식입니다"},
                    websocket
                )
                continue
            
            classified = classify_client_message(raw)
            
            if classified.msg_type == "ping":
                await ws_mgr.send_personal_message(
                    {"type": "pong", "timestamp": classified.timestamp},
                    websocket
                )
    
    except WebSocketDisconnect:
        logger.info("Orders WebSocket disconnected", client_id=client_id, username=username)
    
    except Exception as e:
        logger.error(
            "Orders WebSocket error",
            client_id=client_id,
            username=username,
            error=str(e),
            exc_info=True
        )
    
    finally:
        if client_id:
            try:
                await websocket.close(code=1000)
            except Exception:
                pass  # Connection already closed -- best-effort cleanup
            
            await ws_mgr.disconnect_websocket(websocket)
            logger.debug("Orders WebSocket cleanup completed", client_id=client_id)


@router.websocket("/positions")
async def websocket_positions(
    websocket: WebSocket,
    token: Optional[str] = Query(None)
):
    """
    WebSocket endpoint for real-time position updates
    
    **URL**: `ws://localhost:28001/api/v1/ws/positions?token=<jwt_token>`
    
    **Authentication**: Required JWT token
    
    **Message Types**:
    - `position_update`: Position changed (quantity, P&L, etc.)
    - `position_opened`: New position opened
    - `position_closed`: Position closed
    """
    client_id = None
    username = None
    ws_mgr = get_websocket_manager()
    
    try:
        # Validate JWT token (authentication REQUIRED for positions)
        validation = _validate_websocket_token(token, allow_anonymous=False)
        
        # Reject if invalid or missing
        if not validation.is_valid or validation.should_reject:
            await websocket.accept()
            await websocket.send_json({
                "type": "error",
                "message": validation.error_message,
                "code": "AUTH_REQUIRED"
            })
            await websocket.close(code=WS_CLOSE_POLICY_VIOLATION, reason=validation.error_message)
            logger.debug(
                "Positions WebSocket rejected",
                reason=validation.error_message
            )
            return
        
        username = validation.username
        client_id = make_client_id(username, id(websocket))
        
        # Accept connection
        await websocket.accept()
        
        # Connect to positions room
        await ws_mgr.connect_websocket(
            websocket=websocket,
            client_id=client_id,
            room="positions"
        )
        
        logger.info(
            "Position WebSocket connected",
            client_id=client_id,
            username=username
        )
        
        # Send welcome message
        await ws_mgr.send_personal_message(
            {
                "type": "info",
                "message": "포지션 업데이트 스트리밍 시작되었습니다",
                "client_id": client_id,
                "username": username
            },
            websocket
        )
        
        # Listen for messages
        _msg_times: deque = deque()
        while True:
            data = await websocket.receive_text()
            if not _rate_limit_ok(_msg_times):
                await websocket.close(code=1008, reason="Rate limit exceeded")
                break
            try:
                raw = json.loads(data)
            except json.JSONDecodeError:
                await ws_mgr.send_personal_message(
                    {"type": "error", "message": "잘못된 JSON 형식입니다"},
                    websocket
                )
                continue
            
            classified = classify_client_message(raw)
            
            if classified.msg_type == "ping":
                await ws_mgr.send_personal_message(
                    {"type": "pong", "timestamp": classified.timestamp},
                    websocket
                )
    
    except WebSocketDisconnect:
        logger.info("Positions WebSocket disconnected", client_id=client_id, username=username)
    
    except Exception as e:
        logger.error(
            "Positions WebSocket error",
            client_id=client_id,
            username=username,
            error=str(e),
            exc_info=True
        )
    
    finally:
        if client_id:
            try:
                await websocket.close(code=1000)
            except Exception:
                pass  # Connection already closed -- best-effort cleanup
            
            await ws_mgr.disconnect_websocket(websocket)
            logger.debug("Positions WebSocket cleanup completed", client_id=client_id)


async def _redis_market_data_forwarder(
    websocket: WebSocket,
    client_id: str,
    registry: SubscriptionRegistry,
):
    """
    Background task: Subscribe to Redis market_data channel via a DEDICATED
    Redis pubsub connection and forward messages to WebSocket client.

    Uses its own pubsub connection to avoid concurrency issues with the
    shared RedisPubSubManager's listener task.
    """
    logger.info(f"Starting Redis market data forwarder for client {client_id}")
    ws_mgr = get_websocket_manager()
    ps_mgr = get_pubsub_manager()

    # Use the singleton's redis_url and prefix, but create a dedicated connection
    from redis import asyncio as aioredis

    redis_url = ps_mgr.redis_url
    channel_name = f"{ps_mgr.prefix}market_data"  # e.g. "trading:market_data"
    own_redis = None
    own_pubsub = None

    try:
        own_redis = await aioredis.from_url(
            redis_url, encoding="utf-8", decode_responses=True
        )
        own_pubsub = own_redis.pubsub()
        await own_pubsub.subscribe(channel_name)

        logger.info(
            f"Client {client_id} subscribed to Redis {channel_name} (dedicated connection)"
        )

        logger.debug(f"Client {client_id} entering listen loop...")
        async for message in own_pubsub.listen():
            if message["type"] != "message":
                continue
            try:
                data = message["data"]
                msg = json.loads(data) if isinstance(data, str) else data
                symbol = msg.get("symbol")

                if not registry.is_subscribed(websocket, symbol):
                    continue

                # Handle orderbook messages directly
                if msg.get("type") == "orderbook":
                    envelope = {
                        "type": "orderbook",
                        "symbol": symbol,
                        "data": {
                            "asks": msg.get("asks", []),
                            "bids": msg.get("bids", []),
                        },
                        "timestamp": msg.get("timestamp"),
                    }
                    sent = await ws_mgr.send_personal_message(envelope, websocket)
                else:
                    # Transform price data via domain pure functions
                    payload = transform_redis_market_data(msg)
                    envelope = build_price_update_envelope(payload)
                    sent = await ws_mgr.send_personal_message(envelope, websocket)

                if not sent:
                    logger.info(f"Client {client_id} disconnected, stopping forwarder")
                    return

                logger.debug(
                    f"Forwarded {msg.get('type','price')} to {client_id} symbol={symbol}"
                )
            except Exception as e:
                logger.error(
                    f"Error forwarding market data to client {client_id}",
                    error=str(e),
                    exc_info=True,
                )

    except asyncio.CancelledError:
        logger.info(f"Redis forwarder cancelled for client {client_id}")
        raise
    except Exception as e:
        logger.error(
            f"Redis forwarder error for client {client_id}",
            error=str(e),
            exc_info=True,
        )
    finally:
        try:
            if own_pubsub:
                await own_pubsub.unsubscribe(channel_name)
                await own_pubsub.close()
            if own_redis:
                await own_redis.close()
        except Exception:
            pass  # Best-effort pubsub/redis cleanup -- already closed is fine


@router.websocket("/system-alerts")
async def websocket_system_alerts(
    websocket: WebSocket,
    token: Optional[str] = Query(None),
):
    """
    WebSocket endpoint for real-time system alerts and notifications
    
    Broadcasts:
    - Circuit breaker status changes
    - Critical errors (database, KIS API, etc.)
    - Emergency alerts
    - System degradation warnings
    
    Message Format:
    {
        "type": "alert",
        "severity": "CRITICAL" | "ERROR" | "WARNING" | "INFO",
        "title": "Database Connection Lost",
        "message": "PostgreSQL ������ 3ȸ ��õ� �� �����߽��ϴ�",
        "timestamp": "2024-01-01T10:00:00Z",
        "source": "database",
        "context": {...}
    }
    
    Frontend Integration:
    - Connect to receive real-time system alerts
    - Display toast notifications for CRITICAL/ERROR alerts
    - Show warning banners for degraded services
    - No authentication required (public alerts)
    """
    client_id = str(id(websocket))
    username = ANONYMOUS_USERNAME
    ws_mgr = get_websocket_manager()
    
    try:
        # Validate token (optional - allows anonymous connections for alerts)
        validation_result = _validate_websocket_token(token, allow_anonymous=True)
        
        if validation_result.is_valid and validation_result.username:
            username = validation_result.username
            logger.debug(f"System alerts WebSocket authenticated as {username}")
        else:
            logger.debug("System alerts WebSocket connected (anonymous)")
        
        # Accept connection
        await websocket.accept()
        await ws_mgr.connect_websocket(websocket=websocket, client_id=client_id, room="system_alerts")
        
        logger.info(
            "System alerts WebSocket connected",
            client_id=client_id,
            username=username
        )
        
        # Send welcome message
        await ws_mgr.send_personal_message(
            {
                "type": "connected",
                "message": "시스템 알림 스트리밍 시작되었습니다",
                "timestamp": datetime.now(KST).isoformat()
            },
            websocket
        )
        
        # Keep connection alive and handle incoming messages
        _msg_times: deque = deque()
        while True:
            try:
                data = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=30.0
                )
                if not _rate_limit_ok(_msg_times):
                    await websocket.close(code=1008, reason="Rate limit exceeded")
                    break
                raw = json.loads(data)
                classified = classify_client_message(raw)
                
                if classified.msg_type == "ping":
                    await ws_mgr.send_personal_message(
                        {"type": "pong", "timestamp": datetime.now(KST).isoformat()},
                        websocket
                    )
                    
            except asyncio.TimeoutError:
                # Send keepalive ping
                await ws_mgr.send_personal_message(
                    {"type": "ping", "timestamp": datetime.now(KST).isoformat()},
                    websocket
                )
                continue
                
            except WebSocketDisconnect:
                logger.info(f"System alerts client disconnected: {client_id}")
                break
                
    except Exception as e:
        logger.error(
            "System alerts WebSocket error",
            client_id=client_id,
            username=username,
            error=str(e),
            exc_info=True
        )
    
    finally:
        try:
            await websocket.close(code=1000)
        except Exception:
            pass  # Connection already closed -- best-effort cleanup
        
        await ws_mgr.disconnect_websocket(websocket)
        logger.debug("System alerts WebSocket cleanup completed", client_id=client_id)


@router.websocket("/account")
async def websocket_account(
    websocket: WebSocket,
    token: Optional[str] = Query(None),
):
    """
    WebSocket endpoint for real-time account/balance updates.

    Broadcasts account_update events when portfolio balance, cash,
    or evaluation amount changes (e.g. after order fills).

    Authentication required (JWT via query parameter).
    """
    client_id = str(id(websocket))
    username = ANONYMOUS_USERNAME
    ws_mgr = get_websocket_manager()

    try:
        validation_result = _validate_websocket_token(token, allow_anonymous=False)
        if not validation_result.is_valid:
            await websocket.close(code=WS_CLOSE_POLICY_VIOLATION, reason="Authentication required")
            return
        username = validation_result.username or ANONYMOUS_USERNAME

        await websocket.accept()
        await ws_mgr.connect_websocket(websocket=websocket, client_id=client_id, room="account")

        logger.info("Account WebSocket connected", client_id=client_id, username=username)

        await ws_mgr.send_personal_message(
            {"type": "connected", "message": "계좌 실시간 업데이트 시작", "timestamp": datetime.now(KST).isoformat()},
            websocket,
        )

        _msg_times: deque = deque()
        while True:
            try:
                data = await asyncio.wait_for(websocket.receive_text(), timeout=30.0)
                if not _rate_limit_ok(_msg_times):
                    await websocket.close(code=1008, reason="Rate limit exceeded")
                    break
                raw = json.loads(data)
                classified = classify_client_message(raw)
                if classified.msg_type == "ping":
                    await ws_mgr.send_personal_message(
                        {"type": "pong", "timestamp": datetime.now(KST).isoformat()},
                        websocket,
                    )
            except asyncio.TimeoutError:
                await ws_mgr.send_personal_message(
                    {"type": "ping", "timestamp": datetime.now(KST).isoformat()},
                    websocket,
                )
                continue
            except WebSocketDisconnect:
                logger.info("Account client disconnected: %s", client_id)
                break
    except Exception as e:
        logger.error("Account WebSocket error", client_id=client_id, error=str(e), exc_info=True)
    finally:
        try:
            await websocket.close(code=1000)
        except Exception:
            pass  # Connection already closed -- best-effort cleanup
        await ws_mgr.disconnect_websocket(websocket)


@router.get("/connections", tags=["WebSocket"])
async def get_connections_status():
    """
    Get WebSocket connection statistics
    
    **Response**:
    ```json
    {
        "total_connections": 15,
        "rooms": {
            "market_data": 10,
            "orders": 5
        },
        "active_subscriptions": 15
    }
    ```
    """
    ws_mgr = get_websocket_manager()
    registry = _get_subscription_registry()
    room_counts = {
        room: ws_mgr.get_room_connections_count(room)
        for room in ws_mgr.active_connections.keys()
    }
    status = build_connection_status(
        total=ws_mgr.get_total_connections_count(),
        room_counts=room_counts,
        subscription_count=registry.count,
    )
    return dataclasses.asdict(status)
