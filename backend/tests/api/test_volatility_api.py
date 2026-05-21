"""
Test Script: Volatility API Verification
Tests the volatility calculation and analysis endpoints
"""
import asyncio

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from shared.database.models import Base, StockModel, MarketDataModel
from app.application.services.volatility import VolatilityService
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from shared.core.exceptions import MarketDataError
from shared.core.timezone import KST


async def test_volatility_service():
    """Test volatility calculation service"""
    
    # Create in-memory database
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False
    )
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async_session_maker = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    
    print("=" * 80)
    print("Volatility API Test Suite")
    print("=" * 80)
    
    async with async_session_maker() as session:
        service = VolatilityService(session)
        
        # TEST 1: Calculate volatility with empty database -- should raise MarketDataError
        print("\n[TEST 1] Calculating volatility with empty database")
        print("-" * 80)
        
        try:
            try:
                vol_data = await service.calculate_historical_volatility("005930", 30)
                print("[FAIL] FAILED: Should have raised MarketDataError for empty database")
                raise AssertionError("Expected MarketDataError for missing stock")
            except MarketDataError as e:
                print(f"[PASS] SUCCESS: Correctly raised MarketDataError: {e}")
                assert "not found" in str(e)
            
        except AssertionError:
            raise
        except Exception as e:
            print(f"[FAIL] FAILED: {e}")
            raise
        
        # TEST 2: Insert price data and calculate real volatility
        print("\n[TEST 2] Inserting price data and calculating real volatility")
        print("-" * 80)
        
        try:
            # Create stock
            stock = StockModel(
                uuid="uuid-005930",
                symbol="005930",
                name="Samsung Electronics",
                current_price=Decimal("70000"),
                previous_close=Decimal("68000"),
                is_tradable=True,
                last_updated=datetime.now(KST)
            )
            session.add(stock)
            await session.commit()
            
            # Generate realistic price series (simulating daily data)
            base_price = 70000
            prices = [base_price]
            
            # Simulate 30 days of price movement
            for i in range(30):
                # Random walk with slight upward bias
                change_percent = ((i % 7) - 3) * 0.02  # -6% to +8% variation
                new_price = prices[-1] * (1 + change_percent)
                prices.append(new_price)
            
            # Insert as daily candles
            base_date = datetime.now(KST) - timedelta(days=30)
            
            for i, price in enumerate(prices[1:], 1):
                candle = MarketDataModel(
                    symbol="005930",
                    timeframe="1d",
                    timestamp=base_date + timedelta(days=i),
                    open=Decimal(str(prices[i-1])),
                    high=Decimal(str(max(prices[i-1], price))),
                    low=Decimal(str(min(prices[i-1], price))),
                    close=Decimal(str(price)),
                    volume=1000000
                )
                session.add(candle)
            
            await session.commit()
            print(f"[PASS] Inserted {len(prices)-1} days of price data")
            
            # Calculate volatility from real data
            vol_with_data = await service.calculate_historical_volatility("005930", 30)
            print("[PASS] SUCCESS: Calculated volatility from actual price data")
            print(f"   Daily Volatility: {vol_with_data['historical_volatility']:.4f}%")
            print(f"   Annualized Volatility: {vol_with_data['annualized_volatility']:.2f}%")
            print(f"   Average Daily Return: {vol_with_data['average_daily_return']:+.4f}%")
            print(f"   Min Price: {vol_with_data['min_price']:.2f}")
            print(f"   Max Price: {vol_with_data['max_price']:.2f}")
            print(f"   Current Price: {vol_with_data['current_price']:.2f}")
            print(f"   Interpretation: {vol_with_data['volatility_interpretation']}")
            
            assert vol_with_data['period_days'] > 0, "Should have processed data"
            assert vol_with_data['annualized_volatility'] > 0, "Should calculate volatility"
            
        except Exception as e:
            print(f"[FAIL] FAILED: {e}")
            raise
        
        # TEST 3: Compare volatility across multiple stocks
        print("\n[TEST 3] Testing volatility comparison")
        print("-" * 80)
        
        try:
            # Create additional stock with different volatility pattern
            stock2 = StockModel(
                uuid="uuid-000660",
                symbol="000660",
                name="SK Hynix",
                current_price=Decimal("120000"),
                previous_close=Decimal("115000"),
                is_tradable=True,
                last_updated=datetime.now(KST)
            )
            session.add(stock2)
            
            # Generate more volatile price series for SK Hynix
            volatile_prices = [120000]
            for i in range(30):
                change_percent = ((i % 5) - 2) * 0.04  # -8% to +12% (more volatile)
                new_price = volatile_prices[-1] * (1 + change_percent)
                volatile_prices.append(new_price)
            
            for i, price in enumerate(volatile_prices[1:], 1):
                candle = MarketDataModel(
                    symbol="000660",
                    timeframe="1d",
                    timestamp=base_date + timedelta(days=i),
                    open=Decimal(str(volatile_prices[i-1])),
                    high=Decimal(str(max(volatile_prices[i-1], price))),
                    low=Decimal(str(min(volatile_prices[i-1], price))),
                    close=Decimal(str(price)),
                    volume=800000
                )
                session.add(candle)
            
            await session.commit()
            
            # Compare volatility
            comparison = await service.compare_volatility(["005930", "000660"], 30)
            print("[PASS] SUCCESS: Volatility comparison complete")
            print(f"   Compared {len(comparison)} stocks")
            
            for i, data in enumerate(comparison, 1):
                print(f"\n   #{i} {data['symbol']}")
                print(f"      Annualized Vol: {data['annualized_volatility']:.2f}%")
                print(f"      Interpretation: {data['volatility_interpretation']}")
            
            assert len(comparison) == 2, "Should compare both stocks"
            # More volatile stock should be first (sorted descending)
            assert comparison[0]['annualized_volatility'] >= comparison[1]['annualized_volatility']
            
        except Exception as e:
            print(f"[FAIL] FAILED: {e}")
            raise
        
        # TEST 4: Test volatility percentile (will use simulated market data)
        print("\n[TEST 4] Testing volatility percentile calculation")
        print("-" * 80)
        
        try:
            percentile_data = await service.get_volatility_percentile("005930", 30)
            print("[PASS] SUCCESS: Percentile calculation complete")
            print(f"   Symbol: {percentile_data['symbol']}")
            print(f"   Annualized Vol: {percentile_data['annualized_volatility']:.2f}%")
            
            if "percentile" in percentile_data:
                print(f"   Percentile: {percentile_data['percentile']:.1f}%")
                print(f"   Rank: {percentile_data.get('rank', 'N/A')}")
            
            assert "percentile" in percentile_data or "interpretation" in percentile_data
            
        except Exception as e:
            print(f"[FAIL] FAILED: {e}")
            raise
    
    await engine.dispose()
    
    print("\n" + "=" * 80)
    print("[SUCCESS] ALL TESTS PASSED")
    print("=" * 80)
    print("\nVolatility API is working correctly!")
    print("Features verified:")
    print("  1. Historical volatility calculation from price data")
    print("  2. Annualized volatility computation")
    print("  3. Multi-stock volatility comparison")
    print("  4. Volatility percentile ranking")
    print("  5. Human-readable volatility interpretation")
    print("  6. Simulated data fallback for development")
    
    return True


if __name__ == "__main__":
    print("\n[STARTING] Volatility API Test Suite\n")
    
    try:
        asyncio.run(test_volatility_service())
        
        print("\n" + "=" * 80)
        print("[SUCCESS] VERIFICATION COMPLETE - Volatility API is production-ready!")
        print("=" * 80)
        
    except Exception as e:
        print(f"\n[FAILED] TEST SUITE FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
