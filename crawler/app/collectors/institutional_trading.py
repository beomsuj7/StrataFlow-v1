"""
Institutional Trading Data Crawler

?중 ?정 기?/?국???급 ?이???집

?이???스:
- ?이?금융 (?시??급)
- ?국거래??(KRX) ?보?이?시?템
- 금융감독???자공시

?집 ?이??
- 기? 매수/매도 금액
- ?국??매수/매도 금액
- ?매???매??금액
- 거래??비중
"""

import asyncio
from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any
from enum import Enum
from shared.core.timezone import KST

try:
    import aiohttp
    from bs4 import BeautifulSoup
except ImportError:
    aiohttp = None
    BeautifulSoup = None

from shared.core.logger import get_logger

logger = get_logger(__name__)


class InvestorType(Enum):
    """(docstring)"""
    INSTITUTION = "institution"  # 기?
    FOREIGN = "foreign"  # ?국??
    INDIVIDUAL = "individual"  # 개인
    PENSION = "pension"  # ?기?
    INSURANCE = "insurance"  # 보험
    INVESTMENT_TRUST = "investment_trust"  # ?신


class TradingAction(Enum):
    """(docstring)"""
    NET_BUY = "net_buy"  # ?매??
    NET_SELL = "net_sell"  # ?매??
    NEUTRAL = "neutral"  # 중립


@dataclass
class InstitutionalTrade:
    """(docstring)"""
    symbol: str  # 종목 코드
    stock_name: str  # 종목?
    investor_type: InvestorType  # ?자???형
    
    # 거래 금액 (백만??
    buy_amount: Decimal  # 매수 금액
    sell_amount: Decimal  # 매도 금액
    net_amount: Decimal  # 순매수금액 (buy - sell)
    
    # 거래??(?
    buy_volume: Optional[int] = None
    sell_volume: Optional[int] = None
    net_volume: Optional[int] = None
    
    # 거래 비중 (%)
    trading_percentage: Optional[float] = None
    
    # 메??이??
    trading_date: Optional[str] = None  # 거래??(YYYYMMDD)
    timestamp: Optional[datetime] = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now(KST)
        
        # 순거래량 자동계산
        if self.net_volume is None and self.buy_volume and self.sell_volume:
            self.net_volume = self.buy_volume - self.sell_volume
        
        for field_name in ("buy_amount", "sell_amount", "net_amount"):
            val = getattr(self, field_name)
            if not isinstance(val, Decimal):
                setattr(self, field_name, Decimal(str(val)))
    
    @property
    def action(self) -> TradingAction:
        """(docstring)"""
        if self.net_amount > 0:
            return TradingAction.NET_BUY
        elif self.net_amount < 0:
            return TradingAction.NET_SELL
        return TradingAction.NEUTRAL


@dataclass
class InstitutionalSummary:
    """(docstring)"""
    symbol: str
    stock_name: str
    
    # 기???매??금액
    institution_net: Decimal
    foreign_net: Decimal
    individual_net: Decimal
    
    # ?체 ?매??(기? + ?국??
    total_institutional_net: Decimal
    
    # ?장 지배력 (%)
    institutional_dominance: float
    
    timestamp: Optional[datetime] = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now(KST)
        for field_name in ("institution_net", "foreign_net", "individual_net", "total_institutional_net"):
            val = getattr(self, field_name)
            if not isinstance(val, Decimal):
                setattr(self, field_name, Decimal(str(val)))


@dataclass
class InstitutionalConfig:
    """(docstring)"""
    # ?집 ???
    target_symbols: List[str] = None
    
    # ?집 주기
    check_interval_seconds: int = 60  # 1?(?중 ?시?
    
    # ?집 ?자???형
    target_investor_types: List[InvestorType] = None
    
    # ?청 ?정
    request_timeout: int = 30
    request_delay: float = 0.5
    
    def __post_init__(self):
        if self.target_symbols is None:
            self.target_symbols = []
        
        if self.target_investor_types is None:
            self.target_investor_types = [
                InvestorType.INSTITUTION,
                InvestorType.FOREIGN,
            ]


class NaverInstitutionalCrawler:
    """(docstring)"""
    
    BASE_URL = "https://finance.naver.com/item/frgn.naver"
    
    def __init__(self, session: aiohttp.ClientSession, config: InstitutionalConfig):
        """
        Args:
            session: aiohttp ?션
            config: ?정
        """
        self.session = session
        self.config = config
    
    async def fetch_institutional_trades(
        self,
        symbol: str,
        stock_name: str,
    ) -> List[InstitutionalTrade]:
        """
        기? 거래 ?집
        
        Args:
            symbol: 종목 코드
            stock_name: 종목?
        
        Returns:
            기? 거래 ?이??리스??
        """
        url = f"{self.BASE_URL}?code={symbol}"
        
        try:
            async with self.session.get(
                url,
                timeout=aiohttp.ClientTimeout(total=self.config.request_timeout),
            ) as response:
                if response.status != 200:
                    logger.error(f"Naver institutional error: status={response.status}")
                    return []
                
                html = await response.text()
                soup = BeautifulSoup(html, "html.parser")
                
                # ?이??싱
                trades = []
                
                table = soup.find("table", class_="type2")
                if not table:
                    logger.warning(f"No institutional table for {symbol}")
                    return []
                
                rows = table.find_all("tr")
                
                for row in rows:
                    try:
                        cells = row.find_all("td")
                        
                        if len(cells) < 5:
                            continue
                        
                        # ?짜
                        date_text = cells[0].get_text(strip=True)
                        if not date_text or "?짜" in date_text:
                            continue
                        
                        # 기? (cells[1])
                        institution_text = cells[1].get_text(strip=True)
                        institution_amount = self._parse_amount(institution_text)
                        
                        # ?국??(cells[2])
                        foreign_text = cells[2].get_text(strip=True)
                        foreign_amount = self._parse_amount(foreign_text)
                        
                        # 개인 (cells[3])
                        individual_text = cells[3].get_text(strip=True)
                        individual_amount = self._parse_amount(individual_text)
                        
                        # 기? 거래 ?성
                        if InvestorType.INSTITUTION in self.config.target_investor_types:
                            trades.append(
                                InstitutionalTrade(
                                    symbol=symbol,
                                    stock_name=stock_name,
                                    investor_type=InvestorType.INSTITUTION,
                                    buy_amount=max(0, institution_amount),
                                    sell_amount=max(0, -institution_amount),
                                    net_amount=institution_amount,
                                    trading_date=date_text.replace(".", ""),
                                )
                            )
                        
                        # ?국??거래 ?성
                        if InvestorType.FOREIGN in self.config.target_investor_types:
                            trades.append(
                                InstitutionalTrade(
                                    symbol=symbol,
                                    stock_name=stock_name,
                                    investor_type=InvestorType.FOREIGN,
                                    buy_amount=max(0, foreign_amount),
                                    sell_amount=max(0, -foreign_amount),
                                    net_amount=foreign_amount,
                                    trading_date=date_text.replace(".", ""),
                                )
                            )
                    
                    except Exception as e:
                        logger.warning(f"Parse institutional row error: {e}")
                        continue
                
                logger.info(f"Fetched {len(trades)} institutional trades for {symbol}")
                
                return trades[:10]  # 최근 10??
        
        except asyncio.TimeoutError:
            logger.error(f"Naver institutional timeout for {symbol}")
            return []
        
        except Exception as e:
            logger.error(f"Naver institutional error for {symbol}: {e}")
            return []
    
    def _parse_amount(self, text: str) -> float:
        """
        금액 ?스???싱
        
        Args:
            text: 금액 ?스??(?? "+1,234", "-5,678")
        
        Returns:
            금액 (백만??
        """
        try:
            # ?표 ?거
            text = text.replace(",", "").strip()
            
            if not text or text == "-":
                return 0.0
            
            return float(text)
        
        except Exception as e:
            logger.warning(f"Parse amount error: {text}, {e}")
            return 0.0


class InstitutionalTradingCrawler:
    """(docstring)"""
    
    def __init__(
        self,
        config: InstitutionalConfig,
        callback: Optional[callable] = None,
    ):
        """
        Args:
            config: ?정
            callback: ?이???집 콜백
        """
        if aiohttp is None or BeautifulSoup is None:
            raise ImportError(
                "aiohttp and beautifulsoup4 required. "
                "Install with: pip install aiohttp beautifulsoup4"
            )
        
        self.config = config
        self.callback = callback
        
        # ?롤??태
        self.is_running = False
        self.last_check_time: Optional[datetime] = None
        
        # 최신 ?이??캐시
        self.latest_trades: Dict[str, List[InstitutionalTrade]] = {}
        
        # ?계
        self.total_checks = 0
        self.total_trades_collected = 0
    
    async def start(self):
        """(docstring)"""
        self.is_running = True
        
        logger.info("Institutional Trading Crawler started")
        
        async with aiohttp.ClientSession() as session:
            naver_crawler = NaverInstitutionalCrawler(session, self.config)
            
            while self.is_running:
                try:
                    for symbol in self.config.target_symbols:
                        # 종목?조회
                        stock_name = self._get_stock_name(symbol)
                        
                        # 기? 거래 ?집
                        trades = await naver_crawler.fetch_institutional_trades(
                            symbol, stock_name
                        )
                        
                        if trades:
                            self.latest_trades[symbol] = trades
                            self.total_trades_collected += len(trades)
                            
                            # 콜백 ?출
                            if self.callback:
                                for trade in trades:
                                    try:
                                        if asyncio.iscoroutinefunction(self.callback):
                                            await self.callback(trade)
                                        else:
                                            self.callback(trade)
                                    
                                    except Exception as e:
                                        logger.error(f"Callback error: {e}")
                        
                        await asyncio.sleep(self.config.request_delay)
                    
                    self.total_checks += 1
                    self.last_check_time = datetime.now(KST)
                    
                    # ??
                    await asyncio.sleep(self.config.check_interval_seconds)
                
                except Exception as e:
                    logger.error(f"Crawler error: {e}")
                    await asyncio.sleep(60)
    
    async def stop(self):
        """(docstring)"""
        self.is_running = False
        logger.info("Institutional Trading Crawler stopped")
    
    async def fetch_once(self, symbol: str) -> List[InstitutionalTrade]:
        """
        ??번만 조회 (?스?용)
        
        Args:
            symbol: 종목 코드
        
        Returns:
            기? 거래 ?이??리스??
        """
        stock_name = self._get_stock_name(symbol)
        
        async with aiohttp.ClientSession() as session:
            naver_crawler = NaverInstitutionalCrawler(session, self.config)
            return await naver_crawler.fetch_institutional_trades(symbol, stock_name)
    
    def get_latest_trades(self, symbol: str) -> List[InstitutionalTrade]:
        """(docstring)"""
        return self.latest_trades.get(symbol, [])
    
    def get_summary(self, symbol: str) -> Optional[InstitutionalSummary]:
        """
        기? 거래 ?약
        
        Args:
            symbol: 종목 코드
        
        Returns:
            ?약 ?보
        """
        trades = self.latest_trades.get(symbol, [])
        
        if not trades:
            return None
        
        # 최근 거래 (?번째 ?짜)
        recent_trades = [t for t in trades if t.trading_date == trades[0].trading_date]
        
        institution_net = sum(
            t.net_amount for t in recent_trades
            if t.investor_type == InvestorType.INSTITUTION
        )
        
        foreign_net = sum(
            t.net_amount for t in recent_trades
            if t.investor_type == InvestorType.FOREIGN
        )
        
        individual_net = sum(
            t.net_amount for t in recent_trades
            if t.investor_type == InvestorType.INDIVIDUAL
        )
        
        total_institutional_net = institution_net + foreign_net
        
        # ?장 지배력 (기?+?국???매??/ ?체 거래 * 100)
        total_trading = abs(institution_net) + abs(foreign_net) + abs(individual_net)
        dominance = (
            float(abs(total_institutional_net) / total_trading * 100)
            if total_trading > 0
            else 0.0
        )
        
        return InstitutionalSummary(
            symbol=symbol,
            stock_name=self._get_stock_name(symbol),
            institution_net=institution_net,
            foreign_net=foreign_net,
            individual_net=individual_net,
            total_institutional_net=total_institutional_net,
            institutional_dominance=dominance,
        )
    
    def _get_stock_name(self, symbol: str) -> str:
        """종목명 조회 (임시)"""
        stock_names = {
            "005930": "삼성전자",
            "000660": "SK하이닉스",
            "035720": "카카오",
            "035420": "NAVER",
        }
        
        return stock_names.get(symbol, symbol)
    
    def get_statistics(self) -> Dict[str, Any]:
        """(docstring)"""
        return {
            "is_running": self.is_running,
            "last_check_time": self.last_check_time,
            "total_checks": self.total_checks,
            "total_trades_collected": self.total_trades_collected,
            "cached_symbols": list(self.latest_trades.keys()),
        }


def create_institutional_crawler(
    target_symbols: List[str],
    check_interval_seconds: int = 60,
    target_investor_types: Optional[List[InvestorType]] = None,
    callback: Optional[callable] = None,
) -> InstitutionalTradingCrawler:
    """
    기? 거래 ?롤???성 (?토??수)
    
    Args:
        target_symbols: ?집 ???종목
        check_interval_seconds: 체크 주기
        target_investor_types: ?집 ?자???형
        callback: ?이???집 콜백
    
    Returns:
        InstitutionalTradingCrawler
    """
    config = InstitutionalConfig(
        target_symbols=target_symbols,
        check_interval_seconds=check_interval_seconds,
        target_investor_types=target_investor_types,
    )
    
    return InstitutionalTradingCrawler(
        config=config,
        callback=callback,
    )


# ======================================================================
# KIS API-based Institutional/Foreign Trading Data
# ======================================================================

class KISInstitutionalCollector:
    """Fetch institutional/foreign investor trading data from KIS OpenAPI.

    Functions used:
    - ``foreign_institution_total``: 외국계 전체 매매동향
    - ``inquire_investor``: 종목별 투자자 매매동향
    - ``inquire_investor_daily_by_market``: 시장별 일자별 투자자 매매동향
    """

    @staticmethod
    async def fetch_foreign_institution_total(
        symbol: str,
        start_date: str = "",
        end_date: str = "",
    ) -> List[Dict[str, Any]]:
        """외국계 전체 매매동향 (tr_id: FHPTJ04400000)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.foreign_institution_total,
                pdno=symbol,
                stdt=start_date,
                eddt=end_date,
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS foreign_institution_total failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_investor(
        symbol: str,
    ) -> List[Dict[str, Any]]:
        """종목별 투자자 매매동향 (tr_id: FHKST01010900)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.inquire_investor, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS inquire_investor failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_investor_daily_by_market(
        market_code: str = "0001",
    ) -> List[Dict[str, Any]]:
        """시장별 일자별 투자자 매매동향 (tr_id: FHPTJ04400000)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.inquire_investor_daily_by_market,
                market_code=market_code,
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS inquire_investor_daily_by_market failed: %s", exc)
        return []
