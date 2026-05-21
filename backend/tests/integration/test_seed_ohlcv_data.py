"""
Test DB Seeding - OHLCV Data Generation
==========================================
Validates the seed_ohlcv_data.py script functionality
"""

import asyncio
from datetime import datetime, timedelta, timezone, time
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from shared.database.models import Base, MarketDataModel, StockModel
from shared.core.timezone import KST

seed_ohlcv_data = pytest.importorskip("seed_ohlcv_data", reason="seed_ohlcv_data script not found")
OHLCVGenerator = seed_ohlcv_data.OHLCVGenerator
SEED_STOCKS = seed_ohlcv_data.SEED_STOCKS


def test_ohlcv_generator():
    """Test OHLCV candle generation logic"""
    print("\n[Test 1/4] Testing OHLCV generator...")
    
    generator = OHLCVGenerator(seed=42)
    prev_close = Decimal("70000")
    
    # Generate single candle
    o, h, l, c, v = generator.generate_candle(
        prev_close=prev_close,
        volatility=0.02,
        base_volume=1000000
    )
    
    # Validate OHLC constraints
    assert h >= o, "High must be >= Open"
    assert h >= c, "High must be >= Close"
    assert l <= o, "Low must be <= Open"
    assert l <= c, "Low must be <= Close"
    assert l <= h, "Low must be <= High"
    
    # Validate price range (within 5% of prev_close for single bar)
    assert abs(float(c - prev_close) / float(prev_close)) < 0.05, "Price change too large"
    
    # Validate volume is positive
    assert v > 0, "Volume must be positive"
    
    print(f"  [OK] Generated candle: O={o} H={h} L={l} C={c} V={v}")
    print("  [OK] OHLCV constraints validated")


def test_series_generation():
    """Test multi-day series generation"""
    print("\n[Test 2/4] Testing series generation...")
    
    generator = OHLCVGenerator(seed=42)
    
    end_date = datetime.now(KST)
    start_date = end_date - timedelta(days=5)  # 5 trading days
    
    records = generator.generate_series(
        symbol="005930",
        start_date=start_date,
        end_date=end_date,
        timeframe="1d",
        base_price=Decimal("70000"),
        volatility=0.02,
        base_volume=10000000
    )
    
    # Should have ~5 records (weekdays only)
    assert len(records) >= 3, f"Expected at least 3 records, got {len(records)}"
    assert len(records) <= 5, f"Expected at most 5 records, got {len(records)}"
    
    # Validate each record
    for record in records:
        assert record.symbol == "005930"
        assert record.timeframe == "1d"
        assert record.high >= record.open
        assert record.high >= record.close
        assert record.low <= record.open
        assert record.low <= record.close
        assert record.volume > 0
    
    print(f"  [OK] Generated {len(records)} daily candles")
    print("  [OK] Series generation validated")


def test_intraday_generation():
    """Test intraday (1m) candle generation"""
    print("\n[Test 3/4] Testing intraday generation...")
    
    generator = OHLCVGenerator(seed=42)
    
    # Single trading day -- use a known Monday to avoid weekend skip
    # datetime.now() can fall on weekends, causing 0 records
    monday = datetime(2026, 2, 9, tzinfo=KST)  # Known Monday
    end_date = monday.replace(hour=15, minute=30)
    start_date = monday.replace(hour=9, minute=0)
    
    records = generator.generate_series(
        symbol="005930",
        start_date=start_date,
        end_date=start_date,  # Same day
        timeframe="1m",
        base_price=Decimal("70000"),
        volatility=0.02,
        base_volume=10000000
    )
    
    # Should have 390 bars (6.5 hours * 60 min)
    expected_bars = 390
    assert len(records) > 0, "No records generated"
    assert len(records) <= expected_bars, f"Too many records: {len(records)}"
    
    print(f"  [OK] Generated {len(records)} 1-minute candles")
    print("  [OK] Intraday generation validated")


def test_database_seeding():
    """Test actual database seeding (in-memory SQLite)"""
    print("\n[Test 4/4] Testing database seeding...")
    
    # Create in-memory database
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    
    with Session(engine) as session:
        # Create stock records
        for symbol, name, base_price, vol, volume in SEED_STOCKS[:3]:  # Test with 3 stocks
            import uuid
            stock = StockModel(
                uuid=str(uuid.uuid4()),  # Generate UUID
                symbol=symbol,
                name=name,
                current_price=Decimal(base_price),
                previous_close=Decimal(base_price),
                open_price=Decimal(base_price),
                high_price=Decimal(base_price),
                low_price=Decimal(base_price),
                volume=volume,
                is_tradable=True,
                market="KOSPI"
            )
            session.add(stock)
        
        session.commit()
        
        # Generate and insert market data
        generator = OHLCVGenerator(seed=42)
        
        end_date = datetime.now(KST)
        start_date = end_date - timedelta(days=7)
        
        for symbol, name, base_price, vol, volume in SEED_STOCKS[:3]:
            records = generator.generate_series(
                symbol=symbol,
                start_date=start_date,
                end_date=end_date,
                timeframe="1d",
                base_price=Decimal(base_price),
                volatility=vol,
                base_volume=volume
            )
            session.add_all(records)
        
        session.commit()
        
        # Query back and validate
        stmt = select(MarketDataModel)
        result = session.execute(stmt)
        all_records = result.scalars().all()
        
        assert len(all_records) > 0, "No records inserted"
        
        # Group by symbol
        by_symbol = {}
        for record in all_records:
            by_symbol.setdefault(record.symbol, []).append(record)
        
        assert len(by_symbol) == 3, f"Expected 3 symbols, got {len(by_symbol)}"
        
        print(f"  [OK] Inserted {len(all_records)} records")
        for symbol, records in by_symbol.items():
            print(f"    - {symbol}: {len(records)} candles")
        
        print("  [OK] Database seeding validated")


def main():
    """Run all tests"""
    print("=" * 70)
    print("[Testing] OHLCV Data Seeding Script")
    print("=" * 70)
    
    try:
        test_ohlcv_generator()
        test_series_generation()
        test_intraday_generation()
        test_database_seeding()
        
        print("\n" + "=" * 70)
        print("[SUCCESS] All tests passed!")
        print("=" * 70)
        print("\n[Next steps]")
        print("  1. Run seeding script: python scripts/database/seed_ohlcv_data.py --timeframe 1d --days 365")
        print("  2. Verify data: SELECT COUNT(*), symbol FROM market_data GROUP BY symbol;")
        print("  3. Test WebSocket simulator with real DB data")
        
        return 0
    
    except AssertionError as e:
        print(f"\n[ERROR] Test failed: {e}")
        return 1
    
    except Exception as e:
        print(f"\n[ERROR] Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
