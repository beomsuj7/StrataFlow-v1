"""
Volatility Service
Calculates historical volatility (HV) and provides volatility-based analytics
"""
from typing import List, Optional, Dict
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import math

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, text

from shared.core.logger import get_logger
from shared.core.exceptions import MarketDataError
from shared.database.models import MarketDataModel, StockModel
from shared.core.timezone import KST

logger = get_logger(__name__)


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class VolatilityData:
    """Data class for volatility metrics"""
    def __init__(
        self,
        symbol: str,
        historical_volatility: float,
        annualized_volatility: float,
        period_days: int,
        average_daily_return: float,
        return_std_dev: float,
        min_price: float,
        max_price: float,
        current_price: float,
        timestamp: str
    ):
        self.symbol = symbol
        self.historical_volatility = historical_volatility
        self.annualized_volatility = annualized_volatility
        self.period_days = period_days
        self.average_daily_return = average_daily_return
        self.return_std_dev = return_std_dev
        self.min_price = min_price
        self.max_price = max_price
        self.current_price = current_price
        self.timestamp = timestamp
    
    def dict(self):
        return {
            "symbol": self.symbol,
            "historical_volatility": round(self.historical_volatility, 4),
            "annualized_volatility": round(self.annualized_volatility, 4),
            "period_days": self.period_days,
            "average_daily_return": round(self.average_daily_return, 4),
            "return_std_dev": round(self.return_std_dev, 4),
            "min_price": round(self.min_price, 2),
            "max_price": round(self.max_price, 2),
            "current_price": round(self.current_price, 2),
            "price_range_percent": round((self.max_price - self.min_price) / self.min_price * 100, 2) if self.min_price else 0.0,
            "volatility_interpretation": self._interpret_volatility(),
            "timestamp": self.timestamp
        }
    
    def _interpret_volatility(self) -> str:
        """Provide human-readable interpretation of volatility level"""
        if self.annualized_volatility < 15:
            return "Low (Stable)"
        elif self.annualized_volatility < 30:
            return "Moderate (Normal)"
        elif self.annualized_volatility < 50:
            return "High (Volatile)"
        else:
            return "Very High (Extreme)"


class VolatilityService:
    """Service for calculating and analyzing stock volatility"""
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def calculate_historical_volatility(
        self,
        symbol: str,
        period_days: int = 30
    ) -> Dict:
        """
        Calculate historical volatility (HV) for a stock
        
        Uses closing prices to compute:
        - Daily returns
        - Standard deviation of returns (volatility)
        - Annualized volatility
        
        Args:
            symbol: Stock symbol (6-digit code)
            period_days: Number of days to look back
        
        Returns:
            Dictionary with volatility metrics
        
        Raises:
            MarketDataError: If insufficient data
        """
        try:
            # Get stock info
            stock_stmt = select(StockModel).where(StockModel.symbol == symbol)
            stock_result = await self.session.execute(stock_stmt)
            stock = stock_result.scalar_one_or_none()
            
            if not stock:
                raise MarketDataError(f"Stock {symbol} not found in database")
            
            # Fetch historical price data (use naive datetime for 'timestamp without time zone')
            end_date = _now_kst()
            start_date = end_date - timedelta(days=period_days + 10)  # Extra buffer
            
            price_stmt = select(MarketDataModel).where(
                and_(
                    MarketDataModel.symbol == symbol,
                    MarketDataModel.timeframe == "1d",
                    MarketDataModel.timestamp >= start_date,
                    MarketDataModel.timestamp <= end_date
                )
            ).order_by(MarketDataModel.timestamp)
            
            result = await self.session.execute(price_stmt)
            price_data = result.scalars().all()
            
            if len(price_data) < 2:
                raise MarketDataError(
                    f"Insufficient price data for {symbol} -- need at least 2 data points, got {len(price_data)}. "
                    f"Run OHLCV sync to populate market_data table."
                )
            
            # Calculate daily returns
            returns = []
            prices = [float(p.close) for p in price_data]
            
            for i in range(1, len(prices)):
                daily_return = (prices[i] - prices[i-1]) / prices[i-1]
                returns.append(daily_return)
            
            if not returns:
                raise MarketDataError(f"Unable to calculate returns for {symbol}")
            
            # Calculate volatility statistics
            avg_return = sum(returns) / len(returns)
            variance = sum((r - avg_return) ** 2 for r in returns) / (len(returns) - 1) if len(returns) > 1 else 0
            std_dev = math.sqrt(variance)
            
            # Annualize volatility (assuming 252 trading days per year)
            annualized_vol = std_dev * math.sqrt(252) * 100  # Convert to percentage
            
            min_price = min(prices)
            max_price = max(prices)
            current_price = prices[-1]
            
            volatility_data = VolatilityData(
                symbol=symbol,
                historical_volatility=std_dev * 100,  # Daily volatility in %
                annualized_volatility=annualized_vol,
                period_days=len(returns),
                average_daily_return=avg_return * 100,  # Convert to %
                return_std_dev=std_dev * 100,
                min_price=min_price,
                max_price=max_price,
                current_price=current_price,
                timestamp=datetime.now(KST).isoformat()
            )
            
            logger.info(
                f"Calculated volatility for {symbol}: "
                f"HV={volatility_data.historical_volatility:.2f}%, "
                f"Annualized={volatility_data.annualized_volatility:.2f}%"
            )
            
            return volatility_data.dict()
            
        except MarketDataError:
            raise
        except Exception as e:
            logger.error(f"Failed to calculate volatility for {symbol}: {e}")
            raise MarketDataError(f"Volatility calculation failed: {str(e)}")
    
    async def compare_volatility(
        self,
        symbols: List[str],
        period_days: int = 30
    ) -> List[Dict]:
        """
        Compare volatility across multiple stocks
        
        Args:
            symbols: List of stock symbols
            period_days: Lookback period
        
        Returns:
            List of volatility metrics sorted by annualized volatility
        """
        try:
            import asyncio
            results = await asyncio.gather(
                *(self.calculate_historical_volatility(sym, period_days) for sym in symbols),
                return_exceptions=True,
            )

            valid: list[Dict] = []
            for sym, res in zip(symbols, results):
                if isinstance(res, Exception):
                    logger.warning("Failed to get volatility for %s: %s", sym, res)
                else:
                    valid.append(res)
            
            # Sort by annualized volatility (descending)
            valid.sort(key=lambda x: x["annualized_volatility"], reverse=True)
            
            return valid
            
        except Exception as e:
            logger.error(f"Failed to compare volatility: {e}")
            raise MarketDataError(f"Volatility comparison failed: {str(e)}")
    
    async def get_volatility_percentile(
        self,
        symbol: str,
        period_days: int = 30
    ) -> Dict:
        """
        Get volatility percentile compared to market
        
        Args:
            symbol: Target stock symbol
            period_days: Lookback period
        
        Returns:
            Dict with percentile ranking
        """
        try:
            # Get target volatility
            target_vol = await self.calculate_historical_volatility(symbol, period_days)
            target_annualized = target_vol["annualized_volatility"]

            # --- Batch volatility: single query for all tradable symbols ---
            end_date = _now_kst()
            start_date = end_date - timedelta(days=period_days + 10)

            # Detect dialect: AsyncSession may expose bind via .get_bind()
            try:
                bind = self.session.get_bind()
                dialect_name = bind.dialect.name
            except Exception:
                dialect_name = getattr(getattr(self.session, 'bind', None), 'dialect', None)
                dialect_name = getattr(dialect_name, 'name', 'unknown') if dialect_name else 'unknown'

            if dialect_name == "sqlite":
                # SQLite lacks window functions needed for the batch query;
                # fall back to per-stock sequential calculation.
                stock_result = await self.session.execute(
                    select(StockModel.symbol)
                    .where(StockModel.is_tradable == True, StockModel.current_price.isnot(None))
                    .limit(100)
                )
                symbols = [row[0] for row in stock_result]
                volatilities: list[float] = []
                for sym in symbols:
                    if sym == symbol:
                        continue
                    try:
                        vol = await self.calculate_historical_volatility(sym, period_days)
                        volatilities.append(vol["annualized_volatility"])
                    except Exception:
                        continue
            else:
                batch_stmt = text("""
                    WITH daily AS (
                        SELECT symbol, close,
                               LAG(close) OVER (PARTITION BY symbol ORDER BY timestamp) AS prev_close
                        FROM market_data
                        WHERE timeframe = '1d'
                          AND timestamp >= :start_date
                          AND timestamp <= :end_date
                          AND symbol IN (
                              SELECT symbol FROM stocks
                              WHERE is_tradable = TRUE AND current_price IS NOT NULL
                              LIMIT 100
                          )
                    ),
                    returns AS (
                        SELECT symbol, (close - prev_close) / NULLIF(prev_close, 0) AS ret
                        FROM daily
                        WHERE prev_close IS NOT NULL AND prev_close != 0
                    )
                    SELECT symbol,
                           STDDEV_SAMP(ret) * SQRT(252) * 100 AS ann_vol
                    FROM returns
                    GROUP BY symbol
                    HAVING COUNT(ret) >= 2
                """)
                result = await self.session.execute(
                    batch_stmt, {"start_date": start_date, "end_date": end_date}
                )
                volatilities = [float(row.ann_vol) for row in result if row.ann_vol is not None]
            
            if not volatilities:
                return {
                    **target_vol,
                    "percentile": 50.0,
                    "rank": "N/A",
                    "interpretation": "Insufficient market data for comparison"
                }
            
            # Calculate percentile
            lower_count = sum(1 for v in volatilities if v < target_annualized)
            percentile = (lower_count / len(volatilities)) * 100
            
            # Determine rank
            if percentile < 20:
                rank = "Very Low (Bottom 20%)"
            elif percentile < 40:
                rank = "Low (20-40%)"
            elif percentile < 60:
                rank = "Average (40-60%)"
            elif percentile < 80:
                rank = "High (60-80%)"
            else:
                rank = "Very High (Top 20%)"
            
            return {
                **target_vol,
                "percentile": round(percentile, 1),
                "rank": rank,
                "sample_size": len(volatilities),
                "market_avg_volatility": round(sum(volatilities) / len(volatilities), 2)
            }
            
        except Exception as e:
            logger.error(f"Failed to calculate volatility percentile: {e}")
            raise MarketDataError(f"Percentile calculation failed: {str(e)}")
    
    def _generate_simulated_volatility(self, symbol: str, period_days: int) -> Dict:
        """[REMOVED] Simulated volatility removed -- Zero-Mocking policy.

        Kept as stub to avoid breaking callers.  Raises instead of returning fake data.
        """
        raise MarketDataError(f"No real volatility data available for {symbol}")
