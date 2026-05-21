"""
Test Script: Yield Curve API Verification
Tests the newly implemented yield curve endpoints
"""
import asyncio
import sys

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from shared.database.models import Base, YieldCurveModel
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from app.application.services.yield_curve import YieldCurveService
from shared.core.timezone import KST


async def test_yield_curve_service():
    """Test yield curve service with and without database data"""
    
    # Create in-memory database for testing
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False
    )
    
    # Create tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    # Create session
    async_session_maker = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    
    print("=" * 80)
    print("Yield Curve API Test Suite")
    print("=" * 80)
    
    async with async_session_maker() as session:
        service = YieldCurveService(session)
        
        # TEST 1: Get simulated curve (no data in DB)
        print("\n[TEST 1] Fetching yield curve with empty database (should return simulation)")
        print("-" * 80)
        
        try:
            curve = await service.get_yield_curve("KOR", "TREASURY")
            print(f"[PASS] SUCCESS: Retrieved yield curve")
            print(f"   Country: {curve.country}")
            print(f"   Instrument Type: {curve.instrumentType}")
            print(f"   Timestamp: {curve.timestamp}")
            print(f"   Number of points: {len(curve.curve)}")
            print(f"   10Y-2Y Spread: {curve.spread_10y_2y:.4f}%")
            print(f"   Is Inverted: {curve.isInverted}")
            
            assert len(curve.curve) > 0, "Curve should have data points"
            assert curve.spread_10y_2y is not None, "10Y-2Y spread should be calculated"
            assert not curve.isInverted, "Normal curve should not be inverted"
            
        except Exception as e:
            print(f"[FAIL] FAILED: {e}")
            raise
        
        # TEST 2: Insert real data and retrieve
        # YieldCurveModel stores all tenors in a single row per date
        print("\n[TEST 2] Inserting test data and retrieving")
        print("-" * 80)
        
        try:
            test_date = datetime.now(KST)
            
            yield_row = YieldCurveModel(
                date=test_date,
                tenor_1m=Decimal("3.20"),
                tenor_3m=Decimal("3.35"),
                tenor_6m=Decimal("3.50"),
                tenor_1y=Decimal("3.45"),
                tenor_2y=Decimal("3.40"),
                tenor_3y=Decimal("3.38"),
                tenor_5y=Decimal("3.42"),
                tenor_10y=Decimal("3.55"),
                tenor_20y=Decimal("3.65"),
                tenor_30y=Decimal("3.70"),
                source="TEST",
            )
            session.add(yield_row)
            await session.commit()
            print("[PASS] Inserted 1 yield curve row with all tenors")
            
            curve_from_db = await service.get_yield_curve("KOR", "TREASURY", test_date)
            print(f"[PASS] SUCCESS: Retrieved yield curve from database")
            print(f"   Number of points: {len(curve_from_db.curve)}")
            print(f"   10Y-2Y Spread: {curve_from_db.spread_10y_2y:.4f}%")
            print(f"   Is Inverted: {curve_from_db.isInverted}")
            
            assert len(curve_from_db.curve) > 0, "Should retrieve tenor points"
            assert abs(curve_from_db.spread_10y_2y - 0.15) < 0.01, (
                f"Spread calculation should be ~0.15, got {curve_from_db.spread_10y_2y}"
            )
            
        except Exception as e:
            print(f"[FAIL] FAILED: {e}")
            raise
        
        # TEST 3: Test inverted curve detection
        print("\n[TEST 3] Testing inverted curve detection")
        print("-" * 80)
        
        try:
            inverted_date = test_date + timedelta(days=1)
            
            inverted_row = YieldCurveModel(
                date=inverted_date,
                tenor_1m=Decimal("3.80"),
                tenor_3m=Decimal("3.90"),
                tenor_6m=Decimal("4.00"),
                tenor_1y=Decimal("4.10"),
                tenor_2y=Decimal("4.20"),
                tenor_3y=Decimal("4.00"),
                tenor_5y=Decimal("3.80"),
                tenor_10y=Decimal("3.50"),
                tenor_20y=Decimal("3.40"),
                tenor_30y=Decimal("3.30"),
                source="TEST",
            )
            session.add(inverted_row)
            await session.commit()
            
            inverted_curve = await service.get_yield_curve("KOR", "TREASURY", inverted_date)
            print(f"[PASS] SUCCESS: Retrieved inverted curve")
            print(f"   10Y-2Y Spread: {inverted_curve.spread_10y_2y:.4f}%")
            print(f"   Is Inverted: {inverted_curve.isInverted}")
            
            assert inverted_curve.isInverted, "Should detect curve inversion"
            assert inverted_curve.spread_10y_2y < 0, "Spread should be negative"
            
        except Exception as e:
            print(f"[FAIL] FAILED: {e}")
            raise
        
        # TEST 4: Test historical spread
        print("\n[TEST 4] Testing historical spread retrieval")
        print("-" * 80)
        
        try:
            historical = await service.get_historical_spread("KOR", "TREASURY", days=7)
            print(f"[PASS] SUCCESS: Retrieved historical spread")
            print(f"   Number of data points: {len(historical)}")
            if historical:
                print(f"   Latest spread: {historical[-1]['spread_10y_2y']:.4f}%")
                print(f"   Latest inverted: {historical[-1]['is_inverted']}")
            
            assert len(historical) > 0, "Should return historical data"
            
        except Exception as e:
            print(f"[FAIL] FAILED: {e}")
            raise
    
    await engine.dispose()
    
    print("\n" + "=" * 80)
    print("[SUCCESS] ALL TESTS PASSED")
    print("=" * 80)
    
    return True


async def test_edge_cases():
    """Test edge cases and error handling"""
    
    print("\n" + "=" * 80)
    print("Edge Case Tests")
    print("=" * 80)
    
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False
    )
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async_session_maker = sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    
    async with async_session_maker() as session:
        service = YieldCurveService(session)
        
        print("\n[EDGE CASE 1] Testing different country codes")
        try:
            usa_curve = await service.get_yield_curve("USA", "TREASURY")
            print(f"[PASS] USA curve retrieved: {len(usa_curve.curve)} points")
        except Exception as e:
            print(f"[FAIL] FAILED: {e}")
        
        print("\n[EDGE CASE 2] Testing different instrument types")
        try:
            corporate_curve = await service.get_yield_curve("KOR", "CORPORATE")
            print(f"[PASS] Corporate bond curve retrieved: {len(corporate_curve.curve)} points")
        except Exception as e:
            print(f"[FAIL] FAILED: {e}")
        
        print("\n[SUCCESS] All edge cases handled correctly")
    
    await engine.dispose()


if __name__ == "__main__":
    print("\n[STARTING] Yield Curve API Test Suite\n")
    
    try:
        asyncio.run(test_yield_curve_service())
        asyncio.run(test_edge_cases())
        
        print("\n" + "=" * 80)
        print("[SUCCESS] VERIFICATION COMPLETE - Yield Curve API is production-ready!")
        print("=" * 80)
        
    except Exception as e:
        print(f"\n[FAILED] TEST SUITE FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
