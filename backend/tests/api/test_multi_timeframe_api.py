"""
Test Multi-Timeframe API
Tests the multi-timeframe data aggregation service
"""
import pytest
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

from app.application.services.multi_timeframe import (
    MultiTimeframeService,
    MultiTimeframeRequest,
    Timeframe,
    OHLCVCandle
)
from shared.database.models import MarketDataModel


class TestMultiTimeframeService:
    """Test suite for multi-timeframe service"""
    
    async def test_fetch_single_timeframe(self):
        """Test fetching data for a single timeframe"""
        print("\n[RUNNING] Multi-Timeframe - Single Timeframe")
        
        # Mock database session
        mock_session = MagicMock()
        mock_result = MagicMock()
        
        # Create mock market data
        base_date = datetime(2024, 1, 1, 9, 0, 0)
        mock_records = []
        
        for i in range(30):
            record = MagicMock()
            record.timestamp = base_date + timedelta(days=i)
            record.open= Decimal("70000") + Decimal(i * 100)
            record.high= Decimal("71000") + Decimal(i * 100)
            record.low= Decimal("69000") + Decimal(i * 100)
            record.close= Decimal("70500") + Decimal(i * 100)
            record.volume = 1000000 + (i * 10000)
            mock_records.append(record)
        
        mock_result.scalars.return_value.all.return_value = list(reversed(mock_records))
        mock_session.execute = AsyncMock(return_value=mock_result)
        
        # Create service and make request
        service = MultiTimeframeService(mock_session)
        request = MultiTimeframeRequest(
            symbol="005930",
            timeframes=[Timeframe.DAY_1],
            limit_per_timeframe=30
        )
        
        result = await service.fetch_multi_timeframe(request)
        
        # Assertions
        assert result.symbol == "005930"
        assert "1d" in result.data
        assert result.data["1d"].timeframe == "1d"
        assert result.data["1d"].count == 30
        assert len(result.data["1d"].candles) == 30
        assert result.total_candles == 30
        
        # Verify candle structure
        candle = result.data["1d"].candles[0]
        assert candle.timestamp is not None
        assert candle.open > 0
        assert candle.high >= candle.open
        assert candle.low <= candle.close
        assert candle.volume > 0
        
        # Verify OHLC logic
        assert candle.high >= candle.open
        assert candle.high >= candle.close
        assert candle.low <= candle.open
        assert candle.low <= candle.close
        
        print(f"[PASS] Fetched {len(result.data['1d'].candles)} daily candles")
    
    async def test_fetch_multiple_timeframes(self):
        """Test fetching data for multiple timeframes simultaneously"""
        print("\n[RUNNING] Multi-Timeframe - Multiple Timeframes")
        
        # Mock database session
        mock_session = MagicMock()
        
        async def mock_execute(query):
            """Return different data based on query"""
            mock_result = MagicMock()
            
            # Simulate different amounts of data for different timeframes
            base_date = datetime(2024, 1, 1, 9, 0, 0)
            mock_records = []
            
            # Generate 20 records
            for i in range(20):
                record = MagicMock()
                record.timestamp = base_date + timedelta(days=i)
                record.open= Decimal("70000") + Decimal(i * 100)
                record.high= Decimal("71000") + Decimal(i * 100)
                record.low= Decimal("69000") + Decimal(i * 100)
                record.close= Decimal("70500") + Decimal(i * 100)
                record.volume = 1000000 + (i * 10000)
                mock_records.append(record)
            
            mock_result.scalars.return_value.all.return_value = list(reversed(mock_records))
            return mock_result
        
        mock_session.execute = mock_execute
        
        # Create service and make request
        service = MultiTimeframeService(mock_session)
        request = MultiTimeframeRequest(
            symbol="005930",
            timeframes=[Timeframe.MINUTE_5, Timeframe.DAY_1, Timeframe.WEEK_1],
            limit_per_timeframe=50
        )
        
        result = await service.fetch_multi_timeframe(request)
        
        # Assertions
        assert result.symbol == "005930"
        assert "5m" in result.data
        assert "1d" in result.data
        assert "1w" in result.data
        
        # Each timeframe should have data
        for tf in ["5m", "1d", "1w"]:
            assert result.data[tf].timeframe == tf
            assert result.data[tf].count > 0
            assert len(result.data[tf].candles) > 0
        
        # Total candles should be sum of all timeframes
        expected_total = sum(result.data[tf].count for tf in ["5m", "1d", "1w"])
        assert result.total_candles == expected_total
        
        print(f"[PASS] Fetched data for {len(result.data)} timeframes, total {result.total_candles} candles")
    
    async def test_empty_database(self):
        """Test behavior when database has no data"""
        print("\n[RUNNING] Multi-Timeframe - Empty Database")
        
        # Mock database session returning no data
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(return_value=mock_result)
        
        # Create service and make request
        service = MultiTimeframeService(mock_session)
        request = MultiTimeframeRequest(
            symbol="NODATA",
            timeframes=[Timeframe.DAY_1],
            limit_per_timeframe=30
        )
        
        result = await service.fetch_multi_timeframe(request)
        
        # Assertions - should handle gracefully
        assert result.symbol == "NODATA"
        assert result.total_candles == 0
        assert result.data["1d"].count == 0
        assert len(result.data["1d"].candles) == 0
        
        print("[PASS] Handled empty database gracefully")
    
    async def test_chronological_order(self):
        """Test that candles are returned in chronological order"""
        print("\n[RUNNING] Multi-Timeframe - Chronological Order")
        
        # Mock database session
        mock_session = MagicMock()
        mock_result = MagicMock()
        
        # Create mock data with specific dates
        dates = [
            datetime(2024, 1, 1, 9, 0, 0),
            datetime(2024, 1, 2, 9, 0, 0),
            datetime(2024, 1, 3, 9, 0, 0),
            datetime(2024, 1, 4, 9, 0, 0),
            datetime(2024, 1, 5, 9, 0, 0),
        ]
        
        mock_records = []
        for date in dates:
            record = MagicMock()
            record.timestamp = date
            record.open= Decimal("70000")
            record.high= Decimal("71000")
            record.low= Decimal("69000")
            record.close= Decimal("70500")
            record.volume = 1000000
            mock_records.append(record)
        
        # Return in reverse order (as DB query would)
        mock_result.scalars.return_value.all.return_value = list(reversed(mock_records))
        mock_session.execute = AsyncMock(return_value=mock_result)
        
        # Create service and make request
        service = MultiTimeframeService(mock_session)
        request = MultiTimeframeRequest(
            symbol="005930",
            timeframes=[Timeframe.DAY_1],
            limit_per_timeframe=10
        )
        
        result = await service.fetch_multi_timeframe(request)
        
        # Verify chronological order
        candles = result.data["1d"].candles
        timestamps = [c.timestamp for c in candles]
        
        # Timestamps should be in ascending order
        for i in range(len(timestamps) - 1):
            assert timestamps[i] < timestamps[i + 1], f"Timestamps not in order: {timestamps[i]} >= {timestamps[i+1]}"
        
        print(f"[PASS] {len(candles)} candles returned in chronological order")
    
    async def test_limit_per_timeframe(self):
        """Test that limit_per_timeframe is respected"""
        print("\n[RUNNING] Multi-Timeframe - Limit Per Timeframe")
        
        # Mock database session
        mock_session = MagicMock()
        mock_result = MagicMock()
        
        # Create 100 mock records
        base_date = datetime(2024, 1, 1, 9, 0, 0)
        mock_records = []
        
        for i in range(100):
            record = MagicMock()
            record.timestamp = base_date + timedelta(days=i)
            record.open= Decimal("70000")
            record.high= Decimal("71000")
            record.low= Decimal("69000")
            record.close= Decimal("70500")
            record.volume = 1000000
            mock_records.append(record)
        
        # Only return first 10 (as per limit)
        mock_result.scalars.return_value.all.return_value = list(reversed(mock_records[:10]))
        mock_session.execute = AsyncMock(return_value=mock_result)
        
        # Create service and make request with limit of 10
        service = MultiTimeframeService(mock_session)
        request = MultiTimeframeRequest(
            symbol="005930",
            timeframes=[Timeframe.DAY_1],
            limit_per_timeframe=10
        )
        
        result = await service.fetch_multi_timeframe(request)
        
        # Verify limit is respected
        assert result.data["1d"].count == 10
        assert len(result.data["1d"].candles) == 10
        
        print(f"[PASS] Limit of 10 candles respected")
    
    async def test_aggregate_candles(self):
        """Test candle aggregation logic"""
        print("\n[RUNNING] Multi-Timeframe - Candle Aggregation")
        
        # Create service (no DB needed for this test)
        service = MultiTimeframeService(None)
        
        # Create test candles
        base_date = datetime(2024, 1, 1, 9, 0, 0)
        candles = [
            OHLCVCandle(
                timestamp=base_date + timedelta(minutes=i),
                open=Decimal("70000") + Decimal(i * 10),
                high=Decimal("70100") + Decimal(i * 10),
                low=Decimal("69900") + Decimal(i * 10),
                close=Decimal("70050") + Decimal(i * 10),
                volume=10000
            )
            for i in range(5)
        ]
        
        # Aggregate candles
        aggregated = service._aggregate_candles(candles)
        
        # Verify aggregation logic
        assert aggregated.timestamp == candles[0].timestamp  # First timestamp
        assert aggregated.open == candles[0].open  # First open
        assert aggregated.close == candles[-1].close  # Last close
        assert aggregated.high == max(c.high for c in candles)  # Highest high
        assert aggregated.low == min(c.low for c in candles)  # Lowest low
        assert aggregated.volume == sum(c.volume for c in candles)  # Sum of volumes
        
        print("[PASS] Candle aggregation logic verified")
    
    async def test_all_supported_timeframes(self):
        """Test that all timeframe enums are supported"""
        print("\n[RUNNING] Multi-Timeframe - All Supported Timeframes")
        
        all_timeframes = [
            Timeframe.MINUTE_1,
            Timeframe.MINUTE_5,
            Timeframe.MINUTE_15,
            Timeframe.MINUTE_30,
            Timeframe.HOUR_1,
            Timeframe.HOUR_4,
            Timeframe.DAY_1,
            Timeframe.WEEK_1,
            Timeframe.MONTH_1
        ]
        
        # Mock database session
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []
        mock_session.execute = AsyncMock(return_value=mock_result)
        
        # Create service
        service = MultiTimeframeService(mock_session)
        
        # Test each timeframe individually
        for tf in all_timeframes:
            request = MultiTimeframeRequest(
                symbol="005930",
                timeframes=[tf],
                limit_per_timeframe=10
            )
            
            result = await service.fetch_multi_timeframe(request)
            
            assert tf.value in result.data, f"Timeframe {tf.value} not in response"
            assert result.data[tf.value].timeframe == tf.value
        
        print(f"[PASS] All {len(all_timeframes)} timeframes are supported")


if __name__ == "__main__":
    import asyncio
    
    test = TestMultiTimeframeService()
    
    async def run_all():
        await test.test_fetch_single_timeframe()
        await test.test_fetch_multiple_timeframes()
        await test.test_empty_database()
        await test.test_chronological_order()
        await test.test_limit_per_timeframe()
        await test.test_aggregate_candles()
        await test.test_all_supported_timeframes()
        print("\n[OK] All multi-timeframe tests passed!")
    
    asyncio.run(run_all())
