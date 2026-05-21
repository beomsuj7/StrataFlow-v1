"""
DART (Data Analysis, Retrieval and Transfer System) 공시 ?롤??

금융감독???자공시?스??API??해 ?장기업??공시 ?보??시??집?니??

주요 공시 ?형:
- ?상증자 (Paid-in Capital Increase)
- 무상증자 (Stock Dividend)
- ?금배당 (Cash Dividend)
- 주식배당 (Stock Dividend)
- ?병 (Merger)
- 분할 (Spin-off)

DART API:
- Open API 발급: https://opendart.fss.or.kr/
- ??10,000??한
- ?시?조회 지??
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any
from enum import Enum
import aiohttp
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class DisclosureType(Enum):
    """(docstring)"""
    CAPITAL_INCREASE_PAID = "paid_capital_increase"  # ?상증자
    CAPITAL_INCREASE_FREE = "free_capital_increase"  # 무상증자
    CASH_DIVIDEND = "cash_dividend"  # ?금배당
    STOCK_DIVIDEND = "stock_dividend"  # 주식배당
    MERGER = "merger"  # ?병
    SPIN_OFF = "spin_off"  # 분할
    ACQUISITION = "acquisition"  # ?수?병
    TREASURY_STOCK = "treasury_stock"  # ?기주식
    OTHER = "other"  # 기?


@dataclass
class DisclosureDetail:
    """공시 상세 정보 (유형별 DART API 응답 파싱 결과)"""
    rcept_no: str           # 접수번호
    disclosure_type: DisclosureType
    raw_content: str        # 원본 응답 텍스트

    # 공통 필드
    corp_name: Optional[str] = None
    stock_code: Optional[str] = None
    board_decision_date: Optional[str] = None    # 이사회결의일 (YYYY-MM-DD)
    shareholder_meeting_date: Optional[str] = None  # 주주총회일

    # 유상증자
    capital_increase_amount: Optional[int] = None     # 증자 금액 (원)
    new_shares_count: Optional[int] = None            # 신주 발행 수
    issue_price: Optional[int] = None                 # 발행가액

    # 무상증자
    free_issue_ratio: Optional[str] = None            # 무상증자 비율 (e.g. "1:0.5")

    # 배당
    dividend_per_share: Optional[int] = None          # 주당 배당금 (원)
    dividend_yield: Optional[float] = None            # 배당수익률 (%)
    dividend_record_date: Optional[str] = None        # 배당기준일

    # 파싱 메타
    parsed_at: Optional[datetime] = None

    def __post_init__(self):
        if self.parsed_at is None:
            self.parsed_at = datetime.now(KST)


@dataclass
class DisclosureReport:
    """(docstring)"""
    rcept_no: str  # ?수번호
    corp_code: str  # 고유번호
    corp_name: str  # ?사?
    stock_code: Optional[str]  # 종목코드
    report_nm: str  # 보고?명
    rcept_dt: str  # ?수?자 (YYYYMMDD)
    flr_nm: str  # 공시 ?출?명
    disclosure_type: DisclosureType  # 공시 ?형
    
    # ?세 ?보
    detail: Optional[DisclosureDetail] = None  # 상세 정보 (fetch_disclosure_detail 호출 후)
    remarks: Optional[str] = None  # 비고
    
    # 메??이??
    collected_at: Optional[datetime] = None
    
    def __post_init__(self):
        if self.collected_at is None:
            self.collected_at = datetime.now(KST)


@dataclass
class DARTConfig:
    """(docstring)"""
    api_key: str  # API ?증??
    base_url: str = "https://opendart.fss.or.kr/api"
    
    # ?집 ?정
    check_interval_seconds: int = 300  # 5분마??체크
    lookback_days: int = 1  # 1???까지 조회
    
    # ?터??정
    target_disclosure_types: List[DisclosureType] = None
    
    # ?한
    max_retries: int = 3
    request_timeout: int = 30
    
    def __post_init__(self):
        if self.target_disclosure_types is None:
            self.target_disclosure_types = [
                DisclosureType.CAPITAL_INCREASE_PAID,
                DisclosureType.CAPITAL_INCREASE_FREE,
                DisclosureType.CASH_DIVIDEND,
                DisclosureType.STOCK_DIVIDEND,
            ]


class DARTClient:
    """(docstring)"""
    
    # 공시 키워드 매핑
    DISCLOSURE_KEYWORDS = {
        "유상증자": DisclosureType.CAPITAL_INCREASE_PAID,
        "유상": DisclosureType.CAPITAL_INCREASE_PAID,
        "무상증자": DisclosureType.CAPITAL_INCREASE_FREE,
        "무상": DisclosureType.CAPITAL_INCREASE_FREE,
        "현금배당": DisclosureType.CASH_DIVIDEND,
        "배당": DisclosureType.CASH_DIVIDEND,
        "주식배당": DisclosureType.STOCK_DIVIDEND,
        "합병": DisclosureType.MERGER,
        "분할": DisclosureType.SPIN_OFF,
        "인수": DisclosureType.ACQUISITION,
        "자기주식": DisclosureType.TREASURY_STOCK,
    }
    
    def __init__(self, config: DARTConfig):
        """
        Args:
            config: DART API ?정
        """
        self.config = config
        self.session: Optional[aiohttp.ClientSession] = None
        self._quota_exhausted = False
        
        # ?계
        self.total_requests = 0
        self.successful_requests = 0
        self.failed_requests = 0
    
    async def __aenter__(self):
        """(docstring)"""
        self.session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """(docstring)"""
        if self.session:
            await self.session.close()
    
    async def fetch_disclosures(
        self,
        begin_date: str,
        end_date: str,
        corp_code: Optional[str] = None,
    ) -> List[DisclosureReport]:
        """
        공시 목록 조회
        
        Args:
            begin_date: ?작?자 (YYYYMMDD)
            end_date: 종료?자 (YYYYMMDD)
            corp_code: 고유번호 (?정 기업?조회 ??
        
        Returns:
            공시 보고??리스??
        """
        if not self.session:
            raise RuntimeError("Session not initialized. Use async context manager.")
        
        url = f"{self.config.base_url}/list.json"
        
        params = {
            "crtfc_key": self.config.api_key,
            "bgn_de": begin_date,
            "end_de": end_date,
        }
        
        if corp_code:
            params["corp_code"] = corp_code
        
        self.total_requests += 1
        
        try:
            async with self.session.get(
                url,
                params=params,
                timeout=aiohttp.ClientTimeout(total=self.config.request_timeout),
            ) as response:
                if response.status != 200:
                    self.failed_requests += 1
                    logger.error(f"DART API error: status={response.status}")
                    return []
                
                data = await response.json()
                
                if data.get("status") != "000":
                    self.failed_requests += 1
                    status_code = data.get("status", "")
                    if status_code == "020":
                        logger.warning("DART daily quota exhausted — stopping requests")
                        self._quota_exhausted = True
                    else:
                        logger.error(f"DART API error: {data.get('message')}")
                    return []
                
                self.successful_requests += 1
                
                # 결과 ?싱
                disclosures = []
                
                for item in data.get("list", []):
                    # 공시 ?형 ?별
                    disclosure_type = self._classify_disclosure(item.get("report_nm", ""))
                    
                    # ?터?
                    if disclosure_type not in self.config.target_disclosure_types:
                        continue
                    
                    report = DisclosureReport(
                        rcept_no=item.get("rcept_no"),
                        corp_code=item.get("corp_code"),
                        corp_name=item.get("corp_name"),
                        stock_code=item.get("stock_code"),
                        report_nm=item.get("report_nm"),
                        rcept_dt=item.get("rcept_dt"),
                        flr_nm=item.get("flr_nm"),
                        disclosure_type=disclosure_type,
                        remarks=item.get("rm"),
                    )
                    
                    disclosures.append(report)
                
                logger.info(
                    f"Fetched {len(disclosures)} disclosures "
                    f"(filtered from {len(data.get('list', []))} total)"
                )
                
                return disclosures
        
        except asyncio.TimeoutError:
            self.failed_requests += 1
            logger.error(f"DART API timeout after {self.config.request_timeout}s")
            return []
        
        except Exception as e:
            self.failed_requests += 1
            logger.error(f"DART API exception: {e}")
            return []
    
    def _classify_disclosure(self, report_name: str) -> DisclosureType:
        """
        보고?명?로 공시 ?형 분류
        
        Args:
            report_name: 보고?명
        
        Returns:
            공시 ?형
        """
        for keyword, disclosure_type in self.DISCLOSURE_KEYWORDS.items():
            if keyword in report_name:
                return disclosure_type
        
        return DisclosureType.OTHER
    
    # DART 유형별 상세 API 엔드포인트
    DETAIL_ENDPOINTS = {
        DisclosureType.CAPITAL_INCREASE_PAID: "/piicDecsn.json",     # 유상증자 결정
        DisclosureType.CAPITAL_INCREASE_FREE: "/fricDecsn.json",     # 무상증자 결정
        DisclosureType.CASH_DIVIDEND: "/dviRnk.json",               # 배당 관련
    }

    async def fetch_disclosure_detail(
        self,
        rcept_no: str,
        disclosure_type: Optional[DisclosureType] = None,
    ) -> Optional[DisclosureDetail]:
        """
        공시 상세 정보 조회

        유형별 전용 API가 있으면 구조화된 데이터를 반환하고,
        없으면 /api/document.xml로 원본 텍스트를 수집합니다.

        Args:
            rcept_no: 접수번호
            disclosure_type: 공시 유형 (전용 API 선택에 사용)

        Returns:
            DisclosureDetail 또는 None (실패 시)
        """
        if not self.session:
            raise RuntimeError("Session not initialized. Use async context manager.")

        # 유형별 전용 API 시도
        if disclosure_type and disclosure_type in self.DETAIL_ENDPOINTS:
            detail = await self._fetch_typed_detail(rcept_no, disclosure_type)
            if detail is not None:
                return detail

        # Fallback: document.xml 원본 수집
        return await self._fetch_document_detail(rcept_no, disclosure_type)

    async def _fetch_typed_detail(
        self,
        rcept_no: str,
        disclosure_type: DisclosureType,
    ) -> Optional[DisclosureDetail]:
        """유형별 전용 DART API로 구조화된 상세 정보 조회"""
        endpoint = self.DETAIL_ENDPOINTS.get(disclosure_type)
        if not endpoint:
            return None

        url = f"{self.config.base_url}{endpoint}"
        params = {
            "crtfc_key": self.config.api_key,
            "rcept_no": rcept_no,
        }

        self.total_requests += 1

        try:
            async with self.session.get(
                url,
                params=params,
                timeout=aiohttp.ClientTimeout(total=self.config.request_timeout),
            ) as response:
                if response.status != 200:
                    self.failed_requests += 1
                    logger.warning(
                        f"DART detail API HTTP {response.status} for {rcept_no}"
                    )
                    return None

                data = await response.json()

                if data.get("status") != "000":
                    self.failed_requests += 1
                    logger.warning(
                        f"DART detail API error: {data.get('message')} for {rcept_no}"
                    )
                    return None

                self.successful_requests += 1
                return self._parse_typed_response(rcept_no, disclosure_type, data)

        except asyncio.TimeoutError:
            self.failed_requests += 1
            logger.error(f"DART detail API timeout for {rcept_no}")
            return None
        except Exception as e:
            self.failed_requests += 1
            logger.error(f"DART detail API exception for {rcept_no}: {e}")
            return None

    def _parse_typed_response(
        self,
        rcept_no: str,
        disclosure_type: DisclosureType,
        data: Dict[str, Any],
    ) -> DisclosureDetail:
        """유형별 API 응답을 DisclosureDetail로 변환"""
        items = data.get("list", data.get("group", []))
        first = items[0] if items else {}

        detail = DisclosureDetail(
            rcept_no=rcept_no,
            disclosure_type=disclosure_type,
            raw_content=str(data),
            corp_name=first.get("corp_name") or first.get("corp_cls"),
            stock_code=first.get("stock_code"),
        )

        if disclosure_type == DisclosureType.CAPITAL_INCREASE_PAID:
            detail.new_shares_count = self._safe_int(
                first.get("nstk_ostk_cnt") or first.get("nstk_estk_cnt")
            )
            detail.issue_price = self._safe_int(first.get("slprc"))
            if detail.new_shares_count and detail.issue_price:
                detail.capital_increase_amount = (
                    detail.new_shares_count * detail.issue_price
                )
            detail.board_decision_date = self._format_date(
                first.get("bddd")
            )

        elif disclosure_type == DisclosureType.CAPITAL_INCREASE_FREE:
            detail.free_issue_ratio = first.get("fris_rto")
            detail.new_shares_count = self._safe_int(
                first.get("nstk_ostk_cnt") or first.get("nstk_estk_cnt")
            )
            detail.board_decision_date = self._format_date(
                first.get("bddd")
            )

        elif disclosure_type == DisclosureType.CASH_DIVIDEND:
            detail.dividend_per_share = self._safe_int(
                first.get("stk_dvi") or first.get("lwfr")
            )
            detail.dividend_yield = self._safe_float(first.get("dvi_rt"))
            detail.dividend_record_date = self._format_date(
                first.get("stk_std_dt") or first.get("std_dt")
            )

        return detail

    async def _fetch_document_detail(
        self,
        rcept_no: str,
        disclosure_type: Optional[DisclosureType] = None,
    ) -> Optional[DisclosureDetail]:
        """Fallback: /api/document.xml 원본 텍스트 수집"""
        url = f"{self.config.base_url}/document.xml"
        params = {
            "crtfc_key": self.config.api_key,
            "rcept_no": rcept_no,
        }

        self.total_requests += 1

        try:
            async with self.session.get(
                url,
                params=params,
                timeout=aiohttp.ClientTimeout(total=self.config.request_timeout),
            ) as response:
                if response.status != 200:
                    self.failed_requests += 1
                    return None

                self.successful_requests += 1
                text = await response.text()

                return DisclosureDetail(
                    rcept_no=rcept_no,
                    disclosure_type=disclosure_type or DisclosureType.OTHER,
                    raw_content=text,
                )

        except Exception as e:
            self.failed_requests += 1
            logger.error(f"Fetch document error for {rcept_no}: {e}")
            return None

    @staticmethod
    def _safe_int(value: Any) -> Optional[int]:
        """문자열/숫자를 int로 안전 변환 (쉼표 제거)"""
        if value is None:
            return None
        try:
            return int(str(value).replace(",", "").strip())
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _safe_float(value: Any) -> Optional[float]:
        """문자열/숫자를 float로 안전 변환"""
        if value is None:
            return None
        try:
            return float(str(value).replace(",", "").strip())
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _format_date(value: Any) -> Optional[str]:
        """YYYYMMDD -> YYYY-MM-DD 변환"""
        if not value:
            return None
        s = str(value).strip().replace("-", "")
        if len(s) == 8 and s.isdigit():
            return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
        return str(value)
    
    def get_statistics(self) -> Dict[str, Any]:
        """(docstring)"""
        success_rate = (
            (self.successful_requests / self.total_requests * 100)
            if self.total_requests > 0
            else 0.0
        )
        
        return {
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "success_rate": success_rate,
        }


class DARTDisclosureCrawler:
    """(docstring)"""
    
    def __init__(
        self,
        config: DARTConfig,
        callback: Optional[callable] = None,
        fetch_details: bool = False,
    ):
        """
        Args:
            config: DART API ?정
            callback: ??공시 발견 ???출??콜백 ?수
            fetch_details: True이면 신규 공시 발견 시 상세 정보를 자동 수집하여
                           DisclosureReport.detail에 첨부합니다.
        """
        self.config = config
        self.callback = callback
        self.fetch_details = fetch_details
        self.client = DARTClient(config)
        
        # ?롤??태
        self.is_running = False
        self.last_check_time: Optional[datetime] = None
        self.seen_disclosures: set = set()  # ?수번호 ???
        
        # ?계
        self.total_checks = 0
        self.total_disclosures_found = 0
        self.new_disclosures_found = 0
    
    async def start(self):
        """(docstring)"""
        self.is_running = True
        
        logger.info("DART Disclosure Crawler started")
        
        async with self.client:
            while self.is_running:
                try:
                    if self.client._quota_exhausted:
                        logger.info("DART quota exhausted — sleeping until next day")
                        await asyncio.sleep(3600)
                        continue
                    await self._check_new_disclosures()
                    
                    # ??
                    await asyncio.sleep(self.config.check_interval_seconds)
                
                except Exception as e:
                    logger.error(f"Crawler error: {e}")
                    await asyncio.sleep(60)  # ?러 ??1???
    
    async def stop(self):
        """(docstring)"""
        self.is_running = False
        logger.info("DART Disclosure Crawler stopped")
    
    async def _check_new_disclosures(self):
        """(docstring)"""
        self.total_checks += 1
        
        # 조회 기간 ?정
        end_date = datetime.now(KST)
        begin_date = end_date - timedelta(days=self.config.lookback_days)
        
        begin_date_str = begin_date.strftime("%Y%m%d")
        end_date_str = end_date.strftime("%Y%m%d")
        
        # 공시 조회
        disclosures = await self.client.fetch_disclosures(
            begin_date=begin_date_str,
            end_date=end_date_str,
        )
        
        self.total_disclosures_found += len(disclosures)
        
        # ?규 공시 ?터?
        new_disclosures = []
        
        for disclosure in disclosures:
            if disclosure.rcept_no not in self.seen_disclosures:
                self.seen_disclosures.add(disclosure.rcept_no)

                # 상세 정보 자동 수집
                if self.fetch_details:
                    try:
                        detail = await self.client.fetch_disclosure_detail(
                            rcept_no=disclosure.rcept_no,
                            disclosure_type=disclosure.disclosure_type,
                        )
                        disclosure.detail = detail
                    except Exception as e:
                        logger.error(
                            f"Failed to fetch detail for {disclosure.rcept_no}: {e}"
                        )

                new_disclosures.append(disclosure)
                self.new_disclosures_found += 1
        
        # 콜백 ?출
        if new_disclosures and self.callback:
            for disclosure in new_disclosures:
                try:
                    if asyncio.iscoroutinefunction(self.callback):
                        await self.callback(disclosure)
                    else:
                        self.callback(disclosure)
                
                except Exception as e:
                    logger.error(f"Callback error: {e}")
        
        self.last_check_time = datetime.now(KST)
        
        logger.info(
            f"Check completed: {len(new_disclosures)} new disclosures "
            f"(total: {len(disclosures)})"
        )
    
    async def check_once(self) -> List[DisclosureReport]:
        """
        ??번만 체크 (?스?용)
        
        Returns:
            공시 리스??
        """
        end_date = datetime.now(KST)
        begin_date = end_date - timedelta(days=self.config.lookback_days)
        
        begin_date_str = begin_date.strftime("%Y%m%d")
        end_date_str = end_date.strftime("%Y%m%d")
        
        async with self.client:
            return await self.client.fetch_disclosures(
                begin_date=begin_date_str,
                end_date=end_date_str,
            )
    
    def get_statistics(self) -> Dict[str, Any]:
        """(docstring)"""
        return {
            "is_running": self.is_running,
            "last_check_time": self.last_check_time,
            "total_checks": self.total_checks,
            "total_disclosures_found": self.total_disclosures_found,
            "new_disclosures_found": self.new_disclosures_found,
            "seen_disclosures_count": len(self.seen_disclosures),
            "api_statistics": self.client.get_statistics(),
        }


def create_dart_crawler(
    api_key: str,
    check_interval_seconds: int = 300,
    target_types: Optional[List[DisclosureType]] = None,
    callback: Optional[callable] = None,
    fetch_details: bool = False,
) -> DARTDisclosureCrawler:
    """
    DART ?롤???성 (?토??수)
    
    Args:
        api_key: DART API ?증??
        check_interval_seconds: 체크 주기 (?
        target_types: ?집 ???공시 ?형
        callback: ??공시 발견 ??콜백
        fetch_details: 상세 정보 자동 수집 여부
    
    Returns:
        DARTDisclosureCrawler
    """
    config = DARTConfig(
        api_key=api_key,
        check_interval_seconds=check_interval_seconds,
        target_disclosure_types=target_types,
    )
    
    return DARTDisclosureCrawler(
        config=config,
        callback=callback,
        fetch_details=fetch_details,
    )
