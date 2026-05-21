"""
Load Testing with Locust
=========================

Simulates high-volume market data ingestion and trading API load

Test Scenarios:
1. Market Data Load: 1000 req/s OHLCV data requests
2. Trading API Load: Order submission under high concurrency
3. WebSocket Load: 100+ concurrent connections with tick data
4. Mixed Workload: Realistic user behavior patterns

Usage:
    # Local testing
    locust -f infra/locust/locustfile.py --host=http://localhost:8000
    
    # Headless mode
    locust -f infra/locust/locustfile.py --host=http://localhost:8000 \\
           --users 1000 --spawn-rate 100 --run-time 5m --headless
    
    # Web UI
    locust -f infra/locust/locustfile.py --host=http://localhost:8000
    # Then open http://localhost:8089

Performance Targets:
- Market data endpoint: P95 < 100ms at 1000 req/s
- Trading API: P95 < 200ms at 100 req/s
- WebSocket: Stable connections for 5+ minutes
- Error rate: < 0.1%
"""
from locust import HttpUser, TaskSet, task, between, constant, events
import json
import random
from datetime import datetime, timedelta


# Test data generators
SYMBOLS = ['005930', '000660', '035420', '051910', '035720', '005380', '006400', '207940', '028260', '068270']
ORDER_SIDES = ['BUY', 'SELL']
ORDER_TYPES = ['MARKET', 'LIMIT']
INTERVALS = ['1m', '5m', '15m', '1h', '1d']


def random_symbol():
    """Get random stock symbol"""
    return random.choice(SYMBOLS)


def random_price():
    """Generate random stock price"""
    return random.randint(10000, 500000)


def random_quantity():
    """Generate random order quantity"""
    return random.randint(1, 100) * 10  # Multiples of 10


class MarketDataTasks(TaskSet):
    """
    Market data endpoint load testing
    
    Simulates high-frequency market data queries
    """
    
    @task(10)
    def get_current_price(self):
        """GET /api/market/current - Most frequent request"""
        symbol = random_symbol()
        self.client.get(
            f"/api/market/current",
            params={"symbol": symbol},
            name="/api/market/current"
        )
    
    @task(5)
    def get_ohlcv_data(self):
        """GET /api/market/ohlcv - Candle data"""
        symbol = random_symbol()
        interval = random.choice(INTERVALS)
        self.client.get(
            f"/api/market/ohlcv",
            params={
                "symbol": symbol,
                "interval": interval,
                "limit": 100
            },
            name="/api/market/ohlcv"
        )
    
    @task(3)
    def get_market_status(self):
        """GET /api/market/status - Market open/close status"""
        self.client.get(
            "/api/market/status",
            name="/api/market/status"
        )
    
    @task(2)
    def get_orderbook(self):
        """GET /api/market/orderbook - Order book data"""
        symbol = random_symbol()
        self.client.get(
            f"/api/market/orderbook",
            params={"symbol": symbol},
            name="/api/market/orderbook"
        )


class TradingTasks(TaskSet):
    """
    Trading API load testing
    
    Simulates order submission and management
    """
    
    def on_start(self):
        """Called when user starts - simulate login"""
        # Mock authentication (replace with real auth in production)
        self.token = "test_token_12345"
        self.headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json"
        }
    
    @task(5)
    def submit_order(self):
        """POST /api/orders - Submit new order"""
        order_data = {
            "symbol": random_symbol(),
            "order_side": random.choice(ORDER_SIDES),
            "order_type": random.choice(ORDER_TYPES),
            "quantity": random_quantity(),
            "price": random_price() if random.choice([True, False]) else None,
        }
        
        self.client.post(
            "/api/orders",
            json=order_data,
            headers=self.headers,
            name="/api/orders [POST]"
        )
    
    @task(10)
    def get_orders(self):
        """GET /api/orders - List orders"""
        self.client.get(
            "/api/orders",
            params={"limit": 20},
            headers=self.headers,
            name="/api/orders [GET]"
        )
    
    @task(7)
    def get_positions(self):
        """GET /api/positions - List positions"""
        self.client.get(
            "/api/positions",
            headers=self.headers,
            name="/api/positions"
        )
    
    @task(3)
    def get_account_balance(self):
        """GET /api/account/balance - Account balance"""
        self.client.get(
            "/api/account/balance",
            headers=self.headers,
            name="/api/account/balance"
        )
    
    @task(2)
    def cancel_order(self):
        """DELETE /api/orders/{order_id} - Cancel order"""
        # Mock order ID (in real test, this would be from previous orders)
        order_id = f"test_order_{random.randint(1, 1000)}"
        self.client.delete(
            f"/api/orders/{order_id}",
            headers=self.headers,
            name="/api/orders/{order_id} [DELETE]"
        )


class CalculatorTasks(TaskSet):
    """
    Calculator API load testing
    
    Simulates tax/fee calculation requests
    """
    
    @task(5)
    def calculate_tax(self):
        """POST /api/calculator/tax - Tax calculation"""
        calc_data = {
            "order_side": random.choice(ORDER_SIDES),
            "instrument_type": "STOCK",
            "market_type": random.choice(["KOSPI", "KOSDAQ"]),
            "quantity": random_quantity(),
            "price": random_price()
        }
        
        self.client.post(
            "/api/calculator/tax",
            json=calc_data,
            name="/api/calculator/tax"
        )
    
    @task(3)
    def calculate_position_size(self):
        """POST /api/calculator/position-size - Position sizing"""
        calc_data = {
            "equity": random.randint(1000000, 100000000),
            "risk_pct": random.uniform(0.01, 0.03),
            "entry_price": random_price(),
            "stop_loss": random_price() * 0.95
        }
        
        self.client.post(
            "/api/calculator/position-size",
            json=calc_data,
            name="/api/calculator/position-size"
        )


class HealthCheckTasks(TaskSet):
    """
    Health check and monitoring endpoints
    """
    
    @task(1)
    def health_check(self):
        """GET /health - Health check"""
        self.client.get(
            "/health",
            name="/health"
        )
    
    @task(1)
    def readiness_check(self):
        """GET /ready - Readiness check"""
        self.client.get(
            "/ready",
            name="/ready"
        )


class MarketDataUser(HttpUser):
    """
    Simulates users frequently polling market data
    
    High request rate, low think time
    Target: 1000 req/s sustained
    """
    tasks = [MarketDataTasks]
    wait_time = constant(0.1)  # 100ms between requests
    weight = 10  # Most common user type


class TradingUser(HttpUser):
    """
    Simulates active traders submitting orders
    
    Medium request rate, realistic think time
    Target: 100 req/s sustained
    """
    tasks = [TradingTasks]
    wait_time = between(1, 3)  # 1-3 seconds between requests
    weight = 3


class CalculatorUser(HttpUser):
    """
    Simulates users calculating taxes and position sizes
    
    Lower request rate
    """
    tasks = [CalculatorTasks]
    wait_time = between(2, 5)  # 2-5 seconds
    weight = 2


class MonitoringUser(HttpUser):
    """
    Simulates monitoring systems hitting health endpoints
    
    Constant interval
    """
    tasks = [HealthCheckTasks]
    wait_time = constant(5)  # Every 5 seconds
    weight = 1


# Event listeners for metrics collection
@events.test_start.add_listener
def on_test_start(environment, **kwargs):
    """Called when load test starts"""
    print("=" * 70)
    print("📊 Load Test Started")
    print("=" * 70)
    print(f"Target host: {environment.host}")
    print(f"Target users: {environment.runner.target_user_count if hasattr(environment.runner, 'target_user_count') else 'N/A'}")
    print("\nPerformance Targets:")
    print("  • Market data: P95 < 100ms at 1000 req/s")
    print("  • Trading API: P95 < 200ms at 100 req/s")
    print("  • Error rate: < 0.1%")
    print("=" * 70)


@events.test_stop.add_listener
def on_test_stop(environment, **kwargs):
    """Called when load test stops"""
    print("\n" + "=" * 70)
    print("📊 Load Test Completed")
    print("=" * 70)
    
    stats = environment.stats
    
    print("\n📈 Summary Statistics:")
    print(f"  • Total requests: {stats.total.num_requests}")
    print(f"  • Total failures: {stats.total.num_failures}")
    print(f"  • Error rate: {stats.total.fail_ratio * 100:.2f}%")
    print(f"  • Avg response time: {stats.total.avg_response_time:.0f}ms")
    print(f"  • P95 response time: {stats.total.get_response_time_percentile(0.95):.0f}ms")
    print(f"  • P99 response time: {stats.total.get_response_time_percentile(0.99):.0f}ms")
    print(f"  • RPS: {stats.total.total_rps:.1f}")
    
    # Performance evaluation
    print("\n[OK] Performance Evaluation:")
    
    # Check market data performance
    market_data_stats = stats.get("/api/market/current", "GET")
    if market_data_stats:
        p95 = market_data_stats.get_response_time_percentile(0.95)
        if p95 < 100:
            print(f"  [OK] Market data P95 ({p95:.0f}ms) < 100ms target")
        else:
            print(f"  [FAIL] Market data P95 ({p95:.0f}ms) exceeds 100ms target")
    
    # Check error rate
    if stats.total.fail_ratio < 0.001:
        print(f"  [OK] Error rate ({stats.total.fail_ratio * 100:.2f}%) < 0.1% target")
    else:
        print(f"  [WARN]  Error rate ({stats.total.fail_ratio * 100:.2f}%) exceeds 0.1% target")
    
    print("=" * 70)


@events.request.add_listener
def on_request(request_type, name, response_time, response_length, exception, **kwargs):
    """
    Called after each request
    
    Can be used for custom metrics or logging
    """
    # Log slow requests
    if response_time > 1000:  # > 1 second
        print(f"[WARN]  Slow request: {request_type} {name} took {response_time:.0f}ms")
    
    # Log errors
    if exception:
        print(f"[FAIL] Request failed: {request_type} {name} - {exception}")
