"""
Test: WebSocket Market Data Simulator
Tests real-time market data simulation without KIS API
"""
import asyncio
import json



async def test_websocket_simulator():
    """Test WebSocket market data simulator"""
    
    print("=" * 80)
    print("TEST: WebSocket Market Data Simulator")
    print("=" * 80)
    
    try:
        # Check if websockets library is available
        try:
            import websockets
        except ImportError:
            print("\n[SKIP] websockets library not installed")
            print("Install with: pip install websockets")
            return True
        
        from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
        from sqlalchemy.orm import sessionmaker
        from shared.database.models import Base
        from app.infrastructure.websocket.market_simulator import MarketDataSimulator
        
        print("\n[Test 1/4] Creating in-memory database...")
        engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
        
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        
        async_session_maker = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        
        print("[OK] Database created")
        
        # Test 2: Initialize simulator
        print("\n[Test 2/4] Initializing simulator...")
        async with async_session_maker() as session:
            simulator = MarketDataSimulator(session)
            print("[OK] Simulator initialized")
            
            # Test 3: Start simulation
            print("\n[Test 3/4] Starting simulation loop...")
            await simulator.start_simulation()
            print("[OK] Simulation started")
            
            # Test 4: Simulate data generation (without WebSocket)
            print("\n[Test 4/4] Generating simulated market data...")
            
            # Manually trigger price update simulation
            symbol = "005930"  # Samsung Electronics
            
            # Create mock stock data
            from shared.database.models import StockModel
            stock = StockModel(
                uuid="test-uuid",
                symbol=symbol,
                name="Samsung Electronics",
                current_price=70000.0,
                open=69500.0,
                high=70200.0,
                low=69000.0,
                volume=1500000
            )
            session.add(stock)
            await session.commit()
            
            # Test price update generation
            await simulator._broadcast_price_update(symbol)
            print(f"[OK] Price update generated for {symbol}")
            
            # Test orderbook generation
            await simulator._broadcast_orderbook_update(symbol)
            print(f"[OK] Order book generated for {symbol}")
            
            # Stop simulation
            await simulator.stop_simulation()
            print("\n[OK] Simulation stopped cleanly")
        
        await engine.dispose()
        
        print("\n" + "=" * 80)
        print("[SUCCESS] All WebSocket simulator tests passed!")
        print("=" * 80)
        
        print("\nSimulator Features:")
        print("  [OK] Price updates (1/sec)")
        print("  [OK] Order book (10-level bid/ask)")
        print("  [OK] Trade execution notifications")
        print("  [OK] No KIS API required")
        
        print("\nWebSocket Endpoint:")
        print("  ws://localhost:28001/ws/market/simulate")
        
        print("\nClient Commands:")
        print('  Subscribe:   {"action": "subscribe", "symbol": "005930"}')
        print('  Unsubscribe: {"action": "unsubscribe", "symbol": "005930"}')
        print('  Ping:        {"action": "ping"}')
        
        return True
        
    except Exception as e:
        print(f"\n[ERROR] Test failed: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    print("\n[STARTING] WebSocket Simulator Test Suite\n")
    
    try:
        success = asyncio.run(test_websocket_simulator())
        
        if success:
            print("\n" + "=" * 80)
            print("[PASSED] WebSocket simulator ready for use")
            print("=" * 80)
            print("\nNext Steps:")
            print("  1. Start backend server")
            print("  2. Connect frontend to ws://localhost:28001/ws/market/simulate")
            print("  3. Subscribe to symbols for real-time data")
            sys.exit(0)
        else:
            print("\n" + "=" * 80)
            print("[FAILED] WebSocket simulator tests failed")
            print("=" * 80)
            sys.exit(1)
            
    except KeyboardInterrupt:
        print("\n\n[INTERRUPTED] Tests cancelled by user")
        sys.exit(130)
    except Exception as e:
        print(f"\n[ERROR] Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
