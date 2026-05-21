"""
WebSocket Load Testing with Locust
===================================

Tests WebSocket connection stability under load

Scenario:
- 100+ concurrent WebSocket connections
- Continuous tick data streaming for 5+ minutes
- Connection stability and message throughput

Usage:
    locust -f infra/locust/websocket_load.py --host=ws://localhost:8000
"""
from locust import User, task, between, events
import websocket
import json
import time
import random
from threading import Thread


SYMBOLS = ['005930', '000660', '035420', '051910', '035720']


class WebSocketClient:
    """
    WebSocket client for load testing
    """
    
    def __init__(self, host, user_id):
        self.host = host
        self.user_id = user_id
        self.ws = None
        self.connected = False
        self.message_count = 0
        self.error_count = 0
        self.start_time = None
        
    def connect(self):
        """Connect to WebSocket"""
        try:
            ws_url = self.host.replace('http://', 'ws://').replace('https://', 'wss://')
            self.ws = websocket.WebSocketApp(
                f"{ws_url}/ws/market",
                on_message=self.on_message,
                on_error=self.on_error,
                on_close=self.on_close,
                on_open=self.on_open
            )
            
            # Run in thread
            wst = Thread(target=self.ws.run_forever)
            wst.daemon = True
            wst.start()
            
            # Wait for connection
            timeout = 5
            start = time.time()
            while not self.connected and time.time() - start < timeout:
                time.sleep(0.1)
            
            return self.connected
            
        except Exception as e:
            print(f"WebSocket connection failed: {e}")
            self.error_count += 1
            return False
    
    def on_open(self, ws):
        """Called when connection opens"""
        self.connected = True
        self.start_time = time.time()
        print(f"User {self.user_id}: WebSocket connected")
        
        # Subscribe to symbols
        for symbol in SYMBOLS:
            subscribe_msg = {
                "action": "subscribe",
                "symbol": symbol
            }
            ws.send(json.dumps(subscribe_msg))
    
    def on_message(self, ws, message):
        """Called when message received"""
        self.message_count += 1
        
        # Log every 100 messages
        if self.message_count % 100 == 0:
            elapsed = time.time() - self.start_time
            rate = self.message_count / elapsed if elapsed > 0 else 0
            print(f"User {self.user_id}: Received {self.message_count} messages ({rate:.1f} msg/s)")
    
    def on_error(self, ws, error):
        """Called on error"""
        self.error_count += 1
        print(f"User {self.user_id}: WebSocket error - {error}")
    
    def on_close(self, ws, close_status_code, close_msg):
        """Called when connection closes"""
        self.connected = False
        elapsed = time.time() - self.start_time if self.start_time else 0
        print(f"User {self.user_id}: WebSocket closed after {elapsed:.1f}s ({self.message_count} messages, {self.error_count} errors)")
    
    def disconnect(self):
        """Close WebSocket connection"""
        if self.ws:
            self.ws.close()


class WebSocketUser(User):
    """
    Simulates user with persistent WebSocket connection
    
    Maintains long-lived connection and receives tick data
    """
    wait_time = between(1, 2)
    
    def on_start(self):
        """Called when user starts"""
        self.client = WebSocketClient(self.host, id(self))
        connected = self.client.connect()
        
        if not connected:
            print(f"User {id(self)}: Failed to connect")
            self.environment.runner.quit()
    
    @task
    def keep_alive(self):
        """Keep connection alive and verify message flow"""
        if not self.client.connected:
            print(f"User {id(self)}: Connection lost, reconnecting...")
            self.client.connect()
        
        # Send ping
        if self.client.ws:
            ping_msg = {"action": "ping", "timestamp": time.time()}
            try:
                self.client.ws.send(json.dumps(ping_msg))
            except Exception as e:
                print(f"User {id(self)}: Failed to send ping - {e}")
    
    def on_stop(self):
        """Called when user stops"""
        if self.client:
            self.client.disconnect()


@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    """Called when load test starts"""
    print("=" * 70)
    print("🌐 WebSocket Load Test Started")
    print("=" * 70)
    print(f"Target: {environment.host}")
    print("Test duration: 5+ minutes")
    print("Expected: Stable connections with continuous message flow")
    print("=" * 70)


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    """Called when load test stops"""
    print("\n" + "=" * 70)
    print("🌐 WebSocket Load Test Completed")
    print("=" * 70)
    print("Check output above for:")
    print("  • Connection stability (reconnection attempts)")
    print("  • Message throughput (messages per second)")
    print("  • Error rate")
    print("=" * 70)
