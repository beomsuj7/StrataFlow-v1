"""
Corporate Actions Crawler

기업 ?션 ?벤???동 ?집: 배당?? 권리?? ?면분할, 병합 ??

?집 ?이??
- 배당?일 (Ex-Dividend Date)
- 권리?일 (Ex-Rights Date)
- ?면분할 (Stock Split)
- ?면병합 (Reverse Split)
- ?상증자 (Rights Offering)

?이???스:
- ?이?금융 기업?보
- ?국거래??(KRX)
- DART 공시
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


class ActionType(Enum):
    """(docstring)"""
    DIVIDEND = "dividend"  # 배당
    EX_DIVIDEND = "ex_dividend"  # 배당??
    EX_RIGHTS = "ex_rights"  # 권리??
    STOCK_SPLIT = "stock_split"  # ?면분할
    REVERSE_SPLIT = "reverse_split"  # ?면병합
    RIGHTS_OFFERING = "rights_offering"  # ?상증자
    MERGER = "merger"  # ?병
    DELISTING = "delisting"  # ?장??


@dataclass
class CorporateAction:
    """(docstring)"""
    symbol: str  # 종목 코드
    stock_name: str  # 종목?
    action_type: ActionType  # ?션 ?형
    
    # ?정
    announcement_date: Optional[str] = None  # 공시??(YYYYMMDD)
    record_date: Optional[str] = None  # 기???
    ex_date: Optional[str] = None  # ?일
    payment_date: Optional[str] = None  # 지급일
    
    # ?세 ?보
    dividend_amount: Optional[Decimal] = None  # 배당금(원)
    split_ratio: Optional[str] = None  # 분할 비율 (예: "1:5")
    offering_ratio: Optional[str] = None  # 신주 비율
    offering_price: Optional[Decimal] = None  # 신주가
    
    # 메타데이터
    description: Optional[str] = None
    source_url: Optional[str] = None
    collected_at: Optional[datetime] = None
    
    def __post_init__(self):
        if self.collected_at is None:
            self.collected_at = datetime.now(KST)
        for field_name in ("dividend_amount", "offering_price"):
            val = getattr(self, field_name)
            if val is not None and not isinstance(val, Decimal):
                setattr(self, field_name, Decimal(str(val)))


@dataclass
class CorporateActionConfig:
    """(docstring)"""
    # ?집 ???
    target_symbols: List[str] = None
    
    # ?집 ?션 ?형
    target_action_types: List[ActionType] = None
    
    # ?집 기간
    lookback_days: int = 90  # 과거 90??
    lookahead_days: int = 30  # 미래 30??
    
    # ?집 주기
    check_interval_seconds: int = 3600  # 1?간
    
    # ?청 ?정
    request_timeout: int = 30
    request_delay: float = 1.0
    
    def __post_init__(self):
        if self.target_symbols is None:
            self.target_symbols = []
        
        if self.target_action_types is None:
            self.target_action_types = [
                ActionType.DIVIDEND,
                ActionType.EX_DIVIDEND,
                ActionType.STOCK_SPLIT,
                ActionType.RIGHTS_OFFERING,
            ]


class NaverCorporateActionCrawler:
    """(docstring)"""
    
    COMPANY_URL = "https://finance.naver.com/item/main.naver"
    
    def __init__(self, session: aiohttp.ClientSession, config: CorporateActionConfig):
        """
        Args:
            session: aiohttp ?션
            config: ?정
        """
        self.session = session
        self.config = config
    
    async def fetch_corporate_actions(
        self,
        symbol: str,
        stock_name: str,
    ) -> List[CorporateAction]:
        """
        기업 ?션 ?집
        
        Args:
            symbol: 종목 코드
            stock_name: 종목?
        
        Returns:
            기업 ?션 리스??
        """
        url = f"{self.COMPANY_URL}?code={symbol}"
        
        try:
            async with self.session.get(
                url,
                timeout=aiohttp.ClientTimeout(total=self.config.request_timeout),
            ) as response:
                if response.status != 200:
                    logger.error(f"Naver corporate action error: status={response.status}")
                    return []
                
                html = await response.text()
                soup = BeautifulSoup(html, "html.parser")
                
                actions = []
                
                # 배당 ?보 추출
                dividend_actions = self._parse_dividend_info(soup, symbol, stock_name)
                actions.extend(dividend_actions)
                
                # ?면분할 ?보 (공시 ?이블에??
                split_actions = self._parse_split_info(soup, symbol, stock_name)
                actions.extend(split_actions)
                
                logger.info(f"Fetched {len(actions)} corporate actions for {symbol}")
                
                return actions
        
        except asyncio.TimeoutError:
            logger.error(f"Naver corporate action timeout for {symbol}")
            return []
        
        except Exception as e:
            logger.error(f"Naver corporate action error for {symbol}: {e}")
            return []
    
    def _parse_dividend_info(
        self,
        soup: BeautifulSoup,
        symbol: str,
        stock_name: str,
    ) -> List[CorporateAction]:
        """(docstring)"""
        actions = []
        
        try:
            # 배당 ?보 ?이?
            dividend_table = soup.find("table", class_="per_table")
            
            if not dividend_table:
                return []
            
            rows = dividend_table.find_all("tr")
            
            for row in rows:
                try:
                    cells = row.find_all("td")
                    
                    if len(cells) < 4:
                        continue
                    
                    # 배당?(??
                    dividend_text = cells[3].get_text(strip=True)
                    
                    if not dividend_text or dividend_text == "-":
                        continue
                    
                    # ?표 ?거 ??변??
                    dividend_amount = float(dividend_text.replace(",", ""))
                    
                    if dividend_amount <= 0:
                        continue
                    
                    # 배당 ?션 ?성
                    if ActionType.DIVIDEND in self.config.target_action_types:
                        actions.append(
                            CorporateAction(
                                symbol=symbol,
                                stock_name=stock_name,
                                action_type=ActionType.DIVIDEND,
                                dividend_amount=dividend_amount,
                                description=f"배당?{dividend_amount:,.0f}??",
                            )
                        )
                
                except Exception as e:
                    logger.warning(f"Parse dividend row error: {e}")
                    continue
        
        except Exception as e:
            logger.warning(f"Parse dividend info error: {e}")
        
        return actions
    
    def _parse_split_info(
        self,
        soup: BeautifulSoup,
        symbol: str,
        stock_name: str,
    ) -> List[CorporateAction]:
        """(docstring)"""
        actions = []
        
        try:
            # 공시 ?보?서 분할 관???워??찾기
            disclosure_area = soup.find("div", class_="tb_line")
            
            if not disclosure_area:
                return []
            
            # "분할" ?워???함??공시 찾기
            links = disclosure_area.find_all("a")
            
            for link in links:
                title = link.get_text(strip=True)
                
                if "분할" in title or "병합" in title:
                    # ?면분할 ?는 병합
                    action_type = (
                        ActionType.STOCK_SPLIT if "분할" in title
                        else ActionType.REVERSE_SPLIT
                    )
                    
                    if action_type in self.config.target_action_types:
                        actions.append(
                            CorporateAction(
                                symbol=symbol,
                                stock_name=stock_name,
                                action_type=action_type,
                                description=title,
                                source_url=link.get("href"),
                            )
                        )
        
        except Exception as e:
            logger.warning(f"Parse split info error: {e}")
        
        return actions


class CorporateActionCalendar:
    """(docstring)"""
    
    def __init__(self):
        """(docstring)"""
        # 캘린????소 (?짜?
        self.calendar: Dict[str, List[CorporateAction]] = {}
        
        # 종목??션
        self.by_symbol: Dict[str, List[CorporateAction]] = {}
    
    def add_action(self, action: CorporateAction):
        """
        ?션 추?
        
        Args:
            action: 기업 ?션
        """
        # ?짜?추? (ex_date 기?)
        if action.ex_date:
            if action.ex_date not in self.calendar:
                self.calendar[action.ex_date] = []
            
            self.calendar[action.ex_date].append(action)
        
        # 종목?추?
        if action.symbol not in self.by_symbol:
            self.by_symbol[action.symbol] = []
        
        self.by_symbol[action.symbol].append(action)
    
    def get_actions_by_date(self, date: str) -> List[CorporateAction]:
        """
        ?짜??션 조회
        
        Args:
            date: ?짜 (YYYYMMDD)
        
        Returns:
            ?션 리스??
        """
        return self.calendar.get(date, [])
    
    def get_actions_by_symbol(self, symbol: str) -> List[CorporateAction]:
        """
        종목??션 조회
        
        Args:
            symbol: 종목 코드
        
        Returns:
            ?션 리스??
        """
        return self.by_symbol.get(symbol, [])
    
    def get_upcoming_actions(self, days: int = 7) -> List[CorporateAction]:
        """
        ?후 N???션 조회
        
        Args:
            days: ?수
        
        Returns:
            ?션 리스??
        """
        today = datetime.now(KST)
        upcoming = []
        
        for i in range(days):
            date = (today + timedelta(days=i)).strftime("%Y%m%d")
            upcoming.extend(self.get_actions_by_date(date))
        
        return upcoming
    
    def get_statistics(self) -> Dict[str, Any]:
        """(docstring)"""
        total_actions = sum(len(actions) for actions in self.calendar.values())
        
        # ?션 ?형?카운??
        type_counts = {}
        for actions in self.by_symbol.values():
            for action in actions:
                action_type = action.action_type.value
                type_counts[action_type] = type_counts.get(action_type, 0) + 1
        
        return {
            "total_actions": total_actions,
            "total_dates": len(self.calendar),
            "total_symbols": len(self.by_symbol),
            "by_type": type_counts,
        }


class CorporateActionCrawler:
    """(docstring)"""
    
    def __init__(
        self,
        config: CorporateActionConfig,
        callback: Optional[callable] = None,
    ):
        """
        Args:
            config: ?정
            callback: ?션 ?집 콜백
        """
        if aiohttp is None or BeautifulSoup is None:
            raise ImportError(
                "aiohttp and beautifulsoup4 required. "
                "Install with: pip install aiohttp beautifulsoup4"
            )
        
        self.config = config
        self.callback = callback
        
        # 캘린??
        self.calendar = CorporateActionCalendar()
        
        # ?롤??태
        self.is_running = False
        self.last_check_time: Optional[datetime] = None
        
        # ?계
        self.total_checks = 0
        self.total_actions_collected = 0
    
    async def start(self):
        """(docstring)"""
        self.is_running = True
        
        logger.info("Corporate Action Crawler started")
        
        async with aiohttp.ClientSession() as session:
            naver_crawler = NaverCorporateActionCrawler(session, self.config)
            
            while self.is_running:
                try:
                    for symbol in self.config.target_symbols:
                        # 종목?조회
                        stock_name = self._get_stock_name(symbol)
                        
                        # 기업 ?션 ?집
                        actions = await naver_crawler.fetch_corporate_actions(
                            symbol, stock_name
                        )
                        
                        if actions:
                            for action in actions:
                                # 캘린?에 추?
                                self.calendar.add_action(action)
                                self.total_actions_collected += 1
                                
                                # 콜백 ?출
                                if self.callback:
                                    try:
                                        if asyncio.iscoroutinefunction(self.callback):
                                            await self.callback(action)
                                        else:
                                            self.callback(action)
                                    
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
        logger.info("Corporate Action Crawler stopped")
    
    async def fetch_once(self, symbol: str) -> List[CorporateAction]:
        """
        ??번만 조회 (?스?용)
        
        Args:
            symbol: 종목 코드
        
        Returns:
            기업 ?션 리스??
        """
        stock_name = self._get_stock_name(symbol)
        
        async with aiohttp.ClientSession() as session:
            naver_crawler = NaverCorporateActionCrawler(session, self.config)
            return await naver_crawler.fetch_corporate_actions(symbol, stock_name)
    
    def _get_stock_name(self, symbol: str) -> str:
        """(docstring)"""
        stock_names = {
            "005930": "?성?자",
            "000660": "SK?이?스",
            "035720": "카카??",
            "035420": "NAVER",
        }
        
        return stock_names.get(symbol, symbol)
    
    def get_statistics(self) -> Dict[str, Any]:
        """(docstring)"""
        calendar_stats = self.calendar.get_statistics()
        
        return {
            "is_running": self.is_running,
            "last_check_time": self.last_check_time,
            "total_checks": self.total_checks,
            "total_actions_collected": self.total_actions_collected,
            "calendar_statistics": calendar_stats,
        }


def create_corporate_action_crawler(
    target_symbols: List[str],
    target_action_types: Optional[List[ActionType]] = None,
    check_interval_seconds: int = 3600,
    callback: Optional[callable] = None,
) -> CorporateActionCrawler:
    """
    기업 ?션 ?롤???성 (?토??수)
    
    Args:
        target_symbols: ?집 ???종목
        target_action_types: ?집 ?션 ?형
        check_interval_seconds: 체크 주기
        callback: ?션 ?집 콜백
    
    Returns:
        CorporateActionCrawler
    """
    config = CorporateActionConfig(
        target_symbols=target_symbols,
        target_action_types=target_action_types,
        check_interval_seconds=check_interval_seconds,
    )
    
    return CorporateActionCrawler(
        config=config,
        callback=callback,
    )


# ======================================================================
# KIS API-based Corporate Action Data (KSD Info)
# ======================================================================

# NOTE: KISCorporateActionCollector has been moved to
# ``shared.clients.kis.corporate_actions`` so that other services (backend) can
# use it without cross-service imports. We re-export here to preserve the
# crawler's existing public API.
from shared.clients.kis.corporate_actions import KISCorporateActionCollector  # noqa: F401,E402

# --- Legacy in-file definition kept disabled to avoid name shadowing ---
class _LegacyKISCorporateActionCollector:
    """[DEPRECATED] Use ``shared.clients.kis.corporate_actions`` instead."""

    @staticmethod
    async def fetch_dividend(symbol: str) -> List[Dict[str, Any]]:
        """배당 정보 (KIS ksdinfo_dividend, tr_id: HHKDB669102C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.ksdinfo_dividend,
                pdno=symbol,
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_dividend failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_bonus_issue(symbol: str) -> List[Dict[str, Any]]:
        """무상증자 정보 (KIS ksdinfo_bonus_issue, tr_id: HHKDB669101C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(
                dsf.ksdinfo_bonus_issue,
                pdno=symbol,
            )
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_bonus_issue failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_paidin_capin(symbol: str) -> List[Dict[str, Any]]:
        """유상증자 정보 (KIS ksdinfo_paidin_capin, tr_id: HHKDB669100C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.ksdinfo_paidin_capin, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_paidin_capin failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_merger_split(symbol: str) -> List[Dict[str, Any]]:
        """합병/분할 정보 (KIS ksdinfo_merger_split, tr_id: HHKDB669104C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.ksdinfo_merger_split, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_merger_split failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_cap_decrease(symbol: str) -> List[Dict[str, Any]]:
        """감자 정보 (KIS ksdinfo_cap_dcrs, tr_id: HHKDB669106C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.ksdinfo_cap_dcrs, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_cap_dcrs failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_reverse_split(symbol: str) -> List[Dict[str, Any]]:
        """주식병합 정보 (KIS ksdinfo_rev_split, tr_id: HHKDB669105C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.ksdinfo_rev_split, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_rev_split failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_shareholder_meeting(symbol: str) -> List[Dict[str, Any]]:
        """주주총회 정보 (KIS ksdinfo_sharehld_meet, tr_id: HHKDB669111C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.ksdinfo_sharehld_meet, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_sharehld_meet failed for %s: %s", symbol, exc)
        return []

    @staticmethod
    async def fetch_public_offering(symbol: str) -> List[Dict[str, Any]]:
        """공모 정보 (KIS ksdinfo_pub_offer, tr_id: HHKDB669108C0)"""
        try:
            from shared.clients.kis.functions import domestic_stock_functions as dsf
            from shared.clients.kis.functions import kis_auth as ka

            df = await asyncio.to_thread(dsf.ksdinfo_pub_offer, pdno=symbol)
            ka.smart_sleep()
            if df is not None and not df.empty:
                return df.to_dict(orient="records")
        except Exception as exc:
            logger.warning("KIS ksdinfo_pub_offer failed for %s: %s", symbol, exc)
        return []

    @classmethod
    async def fetch_all(cls, symbol: str) -> Dict[str, List[Dict[str, Any]]]:
        """Fetch all corporate action data from KIS for a given symbol."""
        return {
            "dividend": await cls.fetch_dividend(symbol),
            "bonus_issue": await cls.fetch_bonus_issue(symbol),
            "paid_in_capital": await cls.fetch_paidin_capin(symbol),
            "merger_split": await cls.fetch_merger_split(symbol),
            "capital_decrease": await cls.fetch_cap_decrease(symbol),
            "reverse_split": await cls.fetch_reverse_split(symbol),
            "shareholder_meeting": await cls.fetch_shareholder_meeting(symbol),
            "public_offering": await cls.fetch_public_offering(symbol),
        }
