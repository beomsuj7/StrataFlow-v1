"""
Sector Analysis Service
Provides sector-wide analysis including performance, leading stocks, and rotation signals
"""
from typing import Any, List, Dict, Optional
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from collections import defaultdict

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, func

from shared.core.logger import get_logger
from shared.core.exceptions import MarketDataError
from shared.database.models import StockModel, MarketDataModel
from shared.core.timezone import KST

logger = get_logger(__name__)


class SectorPerformanceData:
    """Data class for sector performance"""
    def __init__(
        self,
        sector_name: str,
        stock_count: int,
        avg_change_percent: float,
        leading_stock: Optional[str] = None,
        leading_stock_change: Optional[float] = None,
        total_volume: Optional[int] = None,
        market_cap: Optional[float] = None
    ):
        self.sector_name = sector_name
        self.stock_count = stock_count
        self.avg_change_percent = avg_change_percent
        self.leading_stock = leading_stock
        self.leading_stock_change = leading_stock_change
        self.total_volume = total_volume
        self.market_cap = market_cap
    
    def dict(self) -> Dict[str, Any]:
        return {
            "sector_name": self.sector_name,
            "stock_count": self.stock_count,
            "avg_change_percent": round(self.avg_change_percent, 2),
            "leading_stock": self.leading_stock,
            "leading_stock_change": round(self.leading_stock_change, 2) if self.leading_stock_change else None,
            "total_volume": self.total_volume,
            "market_cap": self.market_cap
        }


class SectorAnalysisService:
    """Service for sector analysis and rotation detection"""
    
    # Korean stock market sector classification (KOSPI/KOSDAQ sectors)
    # Includes both Korean and English keywords
    SECTOR_KEYWORDS = {
        "Technology": ["반도체", "IT", "소프트웨어", "전자", "컴퓨터", "Electronics", "Samsung", "SK하이닉스", "LG전자"],
        "Finance": ["은행", "증권", "보험", "금융", "Bank", "KB", "신한", "우리은행", "Financial"],
        "Manufacturing": ["제조", "철강", "화학", "기계", "POSCO", "Steel"],
        "Healthcare": ["제약", "바이오", "의료", "헬스케어", "Celltrion", "셀트리온", "Bio"],
        "Consumer": ["유통", "소비재", "식품", "음료", "LG생활", "Consumer"],
        "Energy": ["에너지", "전력", "가스", "석유", "한국전력", "SK에너지", "Energy"],
        "Automotive": ["자동차", "부품", "Motor", "Hyundai", "현대", "기아"],
        "Telecom": ["통신", "방송", "Telecom", "SK텔레콤", "KT"],
        "Construction": ["건설", "부동산", "C&T", "Construction", "현대건설"],
        "Entertainment": ["엔터", "게임", "미디어", "HYBE", "Entertainment", "넷마블", "카카오"]
    }
    
    def __init__(self, session: AsyncSession):
        self.session = session
    
    async def get_sector_performance(
        self,
        timeframe: str = "1D"  # Reserved for future multi-timeframe support
    ) -> List[Dict]:
        """
        Get performance metrics for all sectors
        
        Args:
            timeframe: Time period (1D, 1W, 1M) - currently uses current vs previous close
        
        Returns:
            List of sector performance dictionaries
        """
        try:
            # Fetch all tradable stocks with current price data
            stmt = select(StockModel).where(
                and_(
                    StockModel.is_tradable == True,
                    StockModel.current_price.isnot(None),
                    StockModel.previous_close.isnot(None),
                    StockModel.previous_close > 0
                )
            )
            
            result = await self.session.execute(stmt)
            stocks = result.scalars().all()
            
            if not stocks:
                logger.warning("No stock data available for sector analysis -- returning empty list (no simulated data)")
                return []
            
            # Group stocks by sector
            sector_data = defaultdict(list)
            
            for stock in stocks:
                sector = self._classify_stock_by_sector(stock.name)
                change_percent = (
                    (float(stock.current_price) - float(stock.previous_close)) 
                    / float(stock.previous_close) * 100
                )
                
                sector_data[sector].append({
                    "symbol": stock.symbol,
                    "name": stock.name,
                    "change_percent": change_percent,
                    "volume": stock.volume or 0,
                    "market_cap": float(stock.market_cap) if stock.market_cap else 0
                })
            
            # Calculate sector statistics
            sector_performance = []
            
            for sector, stocks_list in sector_data.items():
                avg_change = sum(s["change_percent"] for s in stocks_list) / len(stocks_list)
                
                # Find leading stock (highest gain)
                leading = max(stocks_list, key=lambda x: x["change_percent"])
                
                total_volume = sum(s["volume"] for s in stocks_list)
                total_market_cap = sum(s["market_cap"] for s in stocks_list)
                
                perf = SectorPerformanceData(
                    sector_name=sector,
                    stock_count=len(stocks_list),
                    avg_change_percent=avg_change,
                    leading_stock=f"{leading['name']} ({leading['symbol']})",
                    leading_stock_change=leading["change_percent"],
                    total_volume=total_volume,
                    market_cap=total_market_cap
                )
                
                sector_performance.append(perf.dict())
            
            # Sort by average change (best performing first)
            sector_performance.sort(key=lambda x: x["avg_change_percent"], reverse=True)
            
            logger.info(f"Sector analysis complete: {len(sector_performance)} sectors analyzed")
            
            return sector_performance
            
        except Exception as e:
            logger.error(f"Failed to analyze sector performance: {e}")
            raise MarketDataError(f"Failed to analyze sectors: {str(e)}")
    
    async def get_sector_rotation_signals(self) -> Dict:
        """
        Detect sector rotation patterns
        
        Returns:
            Dictionary with rotation analysis:
            - hot_sectors: Sectors with strong momentum
            - cold_sectors: Sectors underperforming
            - rotation_detected: Boolean indicating if rotation is happening
        """
        try:
            sector_performance = await self.get_sector_performance("1D")
            
            if not sector_performance:
                return {
                    "hot_sectors": [],
                    "cold_sectors": [],
                    "rotation_detected": False,
                    "message": "Insufficient data for rotation analysis"
                }
            
            # Calculate mean performance
            mean_performance = sum(s["avg_change_percent"] for s in sector_performance) / len(sector_performance)
            std_dev = (
                sum((s["avg_change_percent"] - mean_performance) ** 2 for s in sector_performance) 
                / len(sector_performance)
            ) ** 0.5
            
            # Hot sectors: > mean + 0.5 * std_dev
            hot_threshold = mean_performance + 0.5 * std_dev
            hot_sectors = [
                s for s in sector_performance 
                if s["avg_change_percent"] > hot_threshold
            ]
            
            # Cold sectors: < mean - 0.5 * std_dev
            cold_threshold = mean_performance - 0.5 * std_dev
            cold_sectors = [
                s for s in sector_performance 
                if s["avg_change_percent"] < cold_threshold
            ]
            
            # Rotation detected if there's significant divergence
            rotation_detected = len(hot_sectors) > 0 and len(cold_sectors) > 0 and std_dev > 1.0
            
            return {
                "hot_sectors": hot_sectors,
                "cold_sectors": cold_sectors,
                "rotation_detected": rotation_detected,
                "mean_performance": round(mean_performance, 2),
                "volatility": round(std_dev, 2),
                "analysis_time": datetime.now(KST).isoformat()
            }
            
        except Exception as e:
            logger.error(f"Failed to detect sector rotation: {e}")
            raise MarketDataError(f"Failed to analyze sector rotation: {str(e)}")
    
    def _classify_stock_by_sector(self, stock_name: str) -> str:
        """
        Classify stock into sector based on name keywords
        
        Args:
            stock_name: Korean stock name
        
        Returns:
            Sector name
        """
        for sector, keywords in self.SECTOR_KEYWORDS.items():
            for keyword in keywords:
                if keyword in stock_name:
                    return sector
        
        return "Others"
    
    def _generate_simulated_sector_data(self) -> List[Dict]:
        """[REMOVED] Simulated sector data removed -- Zero-Mocking policy.

        Kept as empty stub to avoid breaking any callers that reference it.
        """
        logger.warning("_generate_simulated_sector_data called -- returning empty list (no dummy data)")
        return []
