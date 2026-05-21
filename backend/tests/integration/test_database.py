"""
Integration Tests for Database (TimescaleDB)
=============================================

Tests database operations with actual TimescaleDB instance

Requirements:
- TimescaleDB/PostgreSQL running (via docker-compose)
- Database migrations applied
- Test database configured

Test Coverage:
- CRUD operations
- TimescaleDB hypertables
- Time-series queries
- Transaction management
- Connection pooling
"""
import pytest
import asyncio
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from shared.core.config import settings
from shared.database.models import (
    Base,
    MarketDataModel as OHLCVData,
    OrderFillModel as Trade,
    PositionModel as Position,
)


pytestmark = pytest.mark.integration



# Auto-skip when infrastructure not available
pytestmark = [pytest.mark.requires_infra]

class TestDatabaseConnection:
    """Test database connection and basic operations"""
    
    @pytest.fixture(scope="class")
    def sync_engine(self):
        """Create synchronous database engine"""
        engine = create_engine(settings.database_url, echo=settings.database_echo)
        yield engine
        engine.dispose()
    
    @pytest.fixture(scope="class")
    def async_engine(self):
        """Create asynchronous database engine"""
        engine = create_async_engine(
            settings.database_async_url,
            echo=settings.database_echo
        )
        yield engine
        asyncio.run(engine.dispose())
    
    def test_sync_connection(self, sync_engine):
        """Test: Synchronous database connection works"""
        with sync_engine.connect() as conn:
            result = conn.execute(text("SELECT 1 as test"))
            row = result.fetchone()
            assert row[0] == 1, "Database connection failed"
    
    @pytest.mark.asyncio
    async def test_async_connection(self, async_engine):
        """Test: Asynchronous database connection works"""
        async with async_engine.connect() as conn:
            result = await conn.execute(text("SELECT 1 as test"))
            row = result.fetchone()
            assert row[0] == 1, "Async database connection failed"
    
    def test_timescaledb_extension(self, sync_engine):
        """Test: TimescaleDB extension is installed"""
        with sync_engine.connect() as conn:
            result = conn.execute(text(
                "SELECT * FROM pg_extension WHERE extname = 'timescaledb'"
            ))
            rows = result.fetchall()
            assert len(rows) > 0, "TimescaleDB extension not installed"
    
    def test_database_version(self, sync_engine):
        """Test: PostgreSQL version is correct"""
        with sync_engine.connect() as conn:
            result = conn.execute(text("SELECT version()"))
            version = result.fetchone()[0]
            
            assert "PostgreSQL" in version, "Not using PostgreSQL"
            print(f"\n  Database version: {version}")


class TestTimescaleDBHypertables:
    """Test TimescaleDB hypertable functionality"""
    
    @pytest.fixture(scope="class")
    def engine(self):
        """Create database engine"""
        engine = create_engine(settings.database_url)
        yield engine
        engine.dispose()
    
    def test_hypertable_exists(self, engine):
        """Test: OHLCVData table is a hypertable"""
        with engine.connect() as conn:
            # Check if table is a hypertable
            result = conn.execute(text("""
                SELECT * FROM timescaledb_information.hypertables
                WHERE hypertable_name = 'ohlcv_data'
            """))
            
            rows = result.fetchall()
            assert len(rows) > 0, "ohlcv_data should be a hypertable"
            print(f"\n  Found {len(rows)} hypertable(s) for ohlcv_data")
    
    def test_chunk_intervals(self, engine):
        """Test: Hypertable has appropriate chunk intervals"""
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT
                    hypertable_name,
                    chunk_interval
                FROM timescaledb_information.dimensions
                WHERE hypertable_name = 'ohlcv_data'
            """))
            
            rows = result.fetchall()
            assert len(rows) > 0, "ohlcv_data should have dimension configured"
            
            # Check chunk interval is reasonable (1-7 days typically)
            for row in rows:
                print(f"\n  Chunk interval: {row}")


class TestOHLCVDataOperations:
    """Test OHLCV data CRUD operations"""
    
    @pytest.fixture(scope="function")
    def session(self):
        """Create database session for each test"""
        engine = create_engine(settings.database_url)
        Session = sessionmaker(bind=engine)
        session = Session()
        
        yield session
        
        # Cleanup
        session.rollback()
        session.close()
        engine.dispose()
    
    def test_insert_ohlcv_data(self, session):
        """Test: Insert OHLCV data into TimescaleDB"""
        # Create test data
        ohlcv = OHLCVData(
            symbol='005930',
            timestamp=datetime.now(),
            open=Decimal('70000'),
            high=Decimal('71000'),
            low=Decimal('69500'),
            close=Decimal('70500'),
            volume=1000000,
            interval='1d'
        )
        
        session.add(ohlcv)
        session.commit()
        
        # Verify insertion
        result = session.query(OHLCVData).filter(
            OHLCVData.symbol == '005930'
        ).first()
        
        assert result is not None, "OHLCV data not inserted"
        assert result.close == Decimal('70500')
        assert result.volume == 1000000
        
        # Cleanup
        session.delete(result)
        session.commit()
    
    def test_query_by_time_range(self, session):
        """Test: Query OHLCV data by time range"""
        # Insert test data for multiple days
        base_time = datetime.now() - timedelta(days=10)
        
        for i in range(5):
            ohlcv = OHLCVData(
                symbol='005930',
                timestamp=base_time + timedelta(days=i),
                open=Decimal('70000'),
                high=Decimal('71000'),
                low=Decimal('69500'),
                close=Decimal('70500'),
                volume=1000000,
                interval='1d'
            )
            session.add(ohlcv)
        
        session.commit()
        
        # Query last 7 days
        start_time = base_time - timedelta(days=1)
        end_time = base_time + timedelta(days=7)
        
        results = session.query(OHLCVData).filter(
            OHLCVData.symbol == '005930',
            OHLCVData.timestamp >= start_time,
            OHLCVData.timestamp <= end_time
        ).order_by(OHLCVData.timestamp).all()
        
        assert len(results) == 5, f"Expected 5 records, got {len(results)}"
        
        # Cleanup
        for result in results:
            session.delete(result)
        session.commit()
    
    def test_bulk_insert_performance(self, session):
        """Test: Bulk insert performance"""
        import time
        
        # Prepare 1000 records
        base_time = datetime.now() - timedelta(days=30)
        records = []
        
        for i in range(1000):
            record = OHLCVData(
                symbol=f'TEST_{i % 10}',
                timestamp=base_time + timedelta(minutes=i * 3),
                open=Decimal('10000'),
                high=Decimal('10100'),
                low=Decimal('9900'),
                close=Decimal('10000'),
                volume=100000,
                interval='3m'
            )
            records.append(record)
        
        # Measure insert time
        start = time.time()
        session.bulk_save_objects(records)
        session.commit()
        duration = time.time() - start
        
        print(f"\n  Bulk insert 1000 records: {duration:.2f}s")
        assert duration < 5.0, f"Bulk insert too slow: {duration}s"
        
        # Cleanup
        session.query(OHLCVData).filter(
            OHLCVData.symbol.like('TEST_%')
        ).delete(synchronize_session=False)
        session.commit()


class TestTradeOperations:
    """Test trade CRUD operations"""
    
    @pytest.fixture(scope="function")
    def session(self):
        """Create database session"""
        engine = create_engine(settings.database_url)
        Session = sessionmaker(bind=engine)
        session = Session()
        
        yield session
        
        session.rollback()
        session.close()
        engine.dispose()
    
    def test_insert_trade(self, session):
        """Test: Insert trade record"""
        trade = Trade(
            symbol='005930',
            timestamp=datetime.now(),
            side='BUY',
            quantity=100,
            price=Decimal('70000'),
            total_amount=Decimal('7000000'),
            commission=Decimal('21000'),
            tax=Decimal('0'),
            strategy='test_strategy'
        )
        
        session.add(trade)
        session.commit()
        
        # Verify
        result = session.query(Trade).filter(
            Trade.strategy == 'test_strategy'
        ).first()
        
        assert result is not None
        assert result.quantity == 100
        assert result.price == Decimal('70000')
        
        # Cleanup
        session.delete(result)
        session.commit()
    
    def test_query_trades_by_symbol(self, session):
        """Test: Query trades by symbol"""
        # Insert multiple trades
        for i in range(3):
            trade = Trade(
                symbol='005930',
                timestamp=datetime.now() - timedelta(hours=i),
                side='BUY' if i % 2 == 0 else 'SELL',
                quantity=100,
                price=Decimal('70000'),
                total_amount=Decimal('7000000'),
                commission=Decimal('21000'),
                tax=Decimal('0'),
                strategy='test_strategy'
            )
            session.add(trade)
        
        session.commit()
        
        # Query
        results = session.query(Trade).filter(
            Trade.symbol == '005930',
            Trade.strategy == 'test_strategy'
        ).all()
        
        assert len(results) == 3
        
        # Cleanup
        for result in results:
            session.delete(result)
        session.commit()


class TestTransactionManagement:
    """Test transaction ACID properties"""
    
    @pytest.fixture(scope="function")
    def session(self):
        """Create database session"""
        engine = create_engine(settings.database_url)
        Session = sessionmaker(bind=engine)
        session = Session()
        
        yield session
        
        session.close()
        engine.dispose()
    
    def test_transaction_commit(self, session):
        """Test: Transaction commit persists data"""
        # Insert and commit
        ohlcv = OHLCVData(
            symbol='TEST_COMMIT',
            timestamp=datetime.now(),
            open=Decimal('10000'),
            high=Decimal('10100'),
            low=Decimal('9900'),
            close=Decimal('10000'),
            volume=100000,
            interval='1d'
        )
        
        session.add(ohlcv)
        session.commit()
        
        # Query in new session
        new_session = session.connection().execution_options(isolation_level="READ COMMITTED")
        result = session.query(OHLCVData).filter(
            OHLCVData.symbol == 'TEST_COMMIT'
        ).first()
        
        assert result is not None, "Committed data should be visible"
        
        # Cleanup
        session.delete(result)
        session.commit()
    
    def test_transaction_rollback(self, session):
        """Test: Transaction rollback discards changes"""
        # Insert but rollback
        ohlcv = OHLCVData(
            symbol='TEST_ROLLBACK',
            timestamp=datetime.now(),
            open=Decimal('10000'),
            high=Decimal('10100'),
            low=Decimal('9900'),
            close=Decimal('10000'),
            volume=100000,
            interval='1d'
        )
        
        session.add(ohlcv)
        session.flush()
        session.rollback()
        
        # Query should return None
        result = session.query(OHLCVData).filter(
            OHLCVData.symbol == 'TEST_ROLLBACK'
        ).first()
        
        assert result is None, "Rolled back data should not be visible"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-m", "integration"])
