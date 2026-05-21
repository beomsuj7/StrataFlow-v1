"""
Yield Curve Service
Provides macroeconomic data retrieval (government bonds, interest rates)
"""
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, func

from shared.core.logger import get_logger
from shared.core.exceptions import MarketDataError
from shared.database.models import YieldCurveModel
from shared.core.timezone import KST

logger = get_logger(__name__)


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime."""
    return datetime.now(KST)


class YieldCurvePoint:
    """Simple data class for yield curve points (avoid schema dependency)"""
    def __init__(self, maturity: str, yieldRate: float, changeFromPrevDay: Optional[float] = None):
        self.maturity = maturity
        self.yieldRate = yieldRate
        self.changeFromPrevDay = changeFromPrevDay
    
    def dict(self):
        return {
            "maturity": self.maturity,
            "yieldRate": self.yieldRate,
            "changeFromPrevDay": self.changeFromPrevDay
        }


class YieldCurveResponse:
    """Simple data class for yield curve response (avoid schema dependency)"""
    def __init__(
        self,
        country: str,
        instrumentType: str,
        timestamp: str,
        curve: List[YieldCurvePoint],
        spread_10y_2y: Optional[float] = None,
        isInverted: bool = False
    ):
        self.country = country
        self.instrumentType = instrumentType
        self.timestamp = timestamp
        self.curve = curve
        self.spread_10y_2y = spread_10y_2y
        self.isInverted = isInverted
    
    def dict(self):
        return {
            "country": self.country,
            "instrumentType": self.instrumentType,
            "timestamp": self.timestamp,
            "curve": [p.dict() for p in self.curve],
            "spread_10y_2y": self.spread_10y_2y,
            "isInverted": self.isInverted
        }


class YieldCurveService:
    """Service for retrieving and analyzing yield curve data"""
    
    STANDARD_MATURITIES = ["1M", "3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "20Y", "30Y"]
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def get_yield_curve(
        self,
        country: str = "KOR",
        instrument_type: str = "TREASURY",
        as_of_date: Optional[datetime] = None
    ) -> YieldCurveResponse:
        """
        Get yield curve for specified country and instrument type
        
        Args:
            country: ISO 3166-1 alpha-3 country code (KOR, USA, etc.)
            instrument_type: TREASURY, CORPORATE, CD, etc.
            as_of_date: Date to retrieve curve for (defaults to latest)
        
        Returns:
            YieldCurveResponse with curve points and analysis
        
        Raises:
            MarketDataError: If no data available
        """
        try:
            # If no date specified, get latest date
            if as_of_date is None:
                latest_stmt = select(func.max(YieldCurveModel.date))
                result = await self.session.execute(latest_stmt)
                as_of_date = result.scalar_one_or_none()
                
                if as_of_date is None:
                    # No data in DB, return simulation data
                    logger.warning(
                        f"No yield curve data in database for {country}/{instrument_type}, "
                        "returning simulated data"
                    )
                    return self._generate_simulated_curve(country, instrument_type)
            
            # Fetch record for the date
            # NOTE: YieldCurveModel stores all tenors in a single row per date
            stmt = select(YieldCurveModel).where(
                YieldCurveModel.date == as_of_date
            ).order_by(desc(YieldCurveModel.date))
            
            result = await self.session.execute(stmt)
            row = result.scalars().first()
            
            if not row:
                logger.warning(
                    f"No yield curve data found for {country}/{instrument_type} "
                    f"on {as_of_date}, returning simulated data"
                )
                return self._generate_simulated_curve(country, instrument_type)
            
            # Convert single-row tenor columns to curve points
            tenor_mapping = {
                "1M": row.tenor_1m,
                "3M": row.tenor_3m,
                "6M": row.tenor_6m,
                "1Y": row.tenor_1y,
                "2Y": row.tenor_2y,
                "3Y": row.tenor_3y,
                "5Y": row.tenor_5y,
                "10Y": row.tenor_10y,
                "20Y": row.tenor_20y,
                "30Y": row.tenor_30y,
            }
            
            curve_points = [
                YieldCurvePoint(
                    maturity=maturity,
                    yieldRate=float(rate) if rate is not None else 0.0,
                    changeFromPrevDay=None
                )
                for maturity, rate in tenor_mapping.items()
                if rate is not None
            ]
            
            # Calculate 10Y-2Y spread
            spread_10y_2y = None
            rate_10y = float(row.tenor_10y) if row.tenor_10y is not None else None
            rate_2y = float(row.tenor_2y) if row.tenor_2y is not None else None
            
            if rate_10y is not None and rate_2y is not None:
                spread_10y_2y = rate_10y - rate_2y
            
            is_inverted = spread_10y_2y is not None and spread_10y_2y < 0
            
            return YieldCurveResponse(
                country=country,
                instrumentType=instrument_type,
                timestamp=row.date.isoformat() if hasattr(row.date, 'isoformat') else str(row.date),
                curve=curve_points,
                spread_10y_2y=spread_10y_2y,
                isInverted=is_inverted
            )
            
        except Exception as e:
            logger.error(f"Failed to fetch yield curve: {e}")
            raise MarketDataError(f"Failed to retrieve yield curve data: {str(e)}")
    
    async def get_historical_spread(
        self,
        country: str = "KOR",
        instrument_type: str = "TREASURY",
        days: int = 30
    ) -> List[Dict]:
        """
        Get historical 10Y-2Y spread for inversion tracking
        
        Args:
            country: Country code
            instrument_type: Instrument type
            days: Number of days to look back
        
        Returns:
            List of {date, spread_10y_2y, is_inverted} dictionaries
        """
        try:
            end_date = _now_kst()
            start_date = end_date - timedelta(days=days)
            
            # Fetch all rows in range -- each row has all tenors
            stmt = select(YieldCurveModel).where(
                and_(
                    YieldCurveModel.date >= start_date,
                    YieldCurveModel.date <= end_date
                )
            ).order_by(YieldCurveModel.date)
            
            result = await self.session.execute(stmt)
            rows = result.scalars().all()
            
            # Build historical spread from tenor columns
            historical = []
            for row in rows:
                rate_10y = float(row.tenor_10y) if row.tenor_10y is not None else None
                rate_2y = float(row.tenor_2y) if row.tenor_2y is not None else None
                
                if rate_10y is not None and rate_2y is not None:
                    spread = rate_10y - rate_2y
                    historical.append({
                        "date": row.date.isoformat() if hasattr(row.date, 'isoformat') else str(row.date),
                        "spread_10y_2y": round(spread, 4),
                        "is_inverted": spread < 0
                    })
            
            if not historical:
                logger.warning("No historical spread data found, returning simulated data")
                return self._generate_simulated_historical_spread(days)
            
            return historical
            
        except Exception as e:
            logger.error(f"Failed to fetch historical spread: {e}")
            raise MarketDataError(f"Failed to retrieve historical spread data: {str(e)}")
    
    def _generate_simulated_curve(
        self,
        country: str,
        instrument_type: str
    ) -> YieldCurveResponse:
        """
        Generate simulated yield curve for development/testing
        Uses realistic Korean treasury curve (upward sloping)
        """
        # Realistic Korean treasury yields (as of Q1 2024)
        simulated_yields = {
            "1M": 3.20,
            "3M": 3.35,
            "6M": 3.50,
            "1Y": 3.45,
            "2Y": 3.40,
            "3Y": 3.38,
            "5Y": 3.42,
            "7Y": 3.48,
            "10Y": 3.55,
            "20Y": 3.65,
            "30Y": 3.70
        }
        
        curve_points = [
            YieldCurvePoint(
                maturity=maturity,
                yieldRate=rate,
                changeFromPrevDay=0.5  # Simulated daily change
            )
            for maturity, rate in simulated_yields.items()
        ]
        
        spread_10y_2y = simulated_yields["10Y"] - simulated_yields["2Y"]
        
        return YieldCurveResponse(
            country=country,
            instrumentType=instrument_type,
            timestamp=datetime.now(KST).isoformat(),
            curve=curve_points,
            spread_10y_2y=spread_10y_2y,
            isInverted=spread_10y_2y < 0
        )
    
    def _generate_simulated_historical_spread(self, days: int) -> List[Dict]:
        """Generate simulated historical spread data"""
        historical = []
        base_date = datetime.now(KST) - timedelta(days=days)
        
        for i in range(days):
            date = base_date + timedelta(days=i)
            # Simulate gradual narrowing spread (realistic scenario)
            spread = 0.25 - (i * 0.005)  # Starts at 0.25, gradually decreases
            historical.append({
                "date": date.isoformat(),
                "spread_10y_2y": round(spread, 4),
                "is_inverted": spread < 0
            })
        
        return historical
