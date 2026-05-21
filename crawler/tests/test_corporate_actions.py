"""
Tests for Corporate Actions Crawler

기업 액션 크롤러 테스트
"""

import asyncio
import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from crawler.app.collectors.corporate_actions import (
    ActionType,
    CorporateAction,
    CorporateActionConfig,
    CorporateActionCalendar,
    NaverCorporateActionCrawler,
    CorporateActionCrawler,
    create_corporate_action_crawler,
)
from shared.core.timezone import KST


# ============================================================================
# Test: ActionType Enum
# ============================================================================

def test_action_type_values():
    """액션 유형 값 확인"""
    assert ActionType.DIVIDEND.value == "dividend"
    assert ActionType.EX_DIVIDEND.value == "ex_dividend"
    assert ActionType.EX_RIGHTS.value == "ex_rights"
    assert ActionType.STOCK_SPLIT.value == "stock_split"
    assert ActionType.REVERSE_SPLIT.value == "reverse_split"
    assert ActionType.RIGHTS_OFFERING.value == "rights_offering"
    assert ActionType.MERGER.value == "merger"
    assert ActionType.DELISTING.value == "delisting"


# ============================================================================
# Test: CorporateAction
# ============================================================================

def test_corporate_action_initialization():
    """기업 액션 초기화"""
    action = CorporateAction(
        symbol="005930",
        stock_name="삼성전자",
        action_type=ActionType.DIVIDEND,
        dividend_amount=1444.0,
        ex_date="20240301",
    )
    
    assert action.symbol == "005930"
    assert action.stock_name == "삼성전자"
    assert action.action_type == ActionType.DIVIDEND
    assert action.dividend_amount == 1444.0
    assert action.ex_date == "20240301"
    assert action.collected_at is not None


def test_corporate_action_dividend():
    """배당 액션"""
    action = CorporateAction(
        symbol="005930",
        stock_name="삼성전자",
        action_type=ActionType.DIVIDEND,
        dividend_amount=1444.0,
        record_date="20240229",
        ex_date="20240301",
        payment_date="20240415",
    )
    
    assert action.action_type == ActionType.DIVIDEND
    assert action.dividend_amount == 1444.0
    assert action.record_date == "20240229"
    assert action.ex_date == "20240301"
    assert action.payment_date == "20240415"


def test_corporate_action_stock_split():
    """액면분할 액션"""
    action = CorporateAction(
        symbol="035720",
        stock_name="카카오",
        action_type=ActionType.STOCK_SPLIT,
        split_ratio="1:5",
        ex_date="20240315",
    )
    
    assert action.action_type == ActionType.STOCK_SPLIT
    assert action.split_ratio == "1:5"
    assert action.ex_date == "20240315"


# ============================================================================
# Test: CorporateActionConfig
# ============================================================================

def test_corporate_action_config_initialization():
    """설정 초기화"""
    config = CorporateActionConfig(
        target_symbols=["005930", "000660"],
        check_interval_seconds=1800,
    )
    
    assert config.target_symbols == ["005930", "000660"]
    assert config.check_interval_seconds == 1800
    assert config.lookback_days == 90
    assert config.lookahead_days == 30


def test_corporate_action_config_default_action_types():
    """기본 액션 유형"""
    config = CorporateActionConfig()
    
    assert ActionType.DIVIDEND in config.target_action_types
    assert ActionType.EX_DIVIDEND in config.target_action_types
    assert ActionType.STOCK_SPLIT in config.target_action_types
    assert ActionType.RIGHTS_OFFERING in config.target_action_types


def test_corporate_action_config_custom_action_types():
    """커스텀 액션 유형"""
    config = CorporateActionConfig(
        target_action_types=[
            ActionType.DIVIDEND,
            ActionType.STOCK_SPLIT,
        ]
    )
    
    assert len(config.target_action_types) == 2
    assert ActionType.DIVIDEND in config.target_action_types
    assert ActionType.STOCK_SPLIT in config.target_action_types


# ============================================================================
# Test: CorporateActionCalendar
# ============================================================================

def test_calendar_add_action():
    """액션 추가"""
    calendar = CorporateActionCalendar()
    
    action = CorporateAction(
        symbol="005930",
        stock_name="삼성전자",
        action_type=ActionType.DIVIDEND,
        dividend_amount=1444.0,
        ex_date="20240301",
    )
    
    calendar.add_action(action)
    
    # 날짜별 조회
    actions = calendar.get_actions_by_date("20240301")
    assert len(actions) == 1
    assert actions[0].symbol == "005930"
    
    # 종목별 조회
    actions = calendar.get_actions_by_symbol("005930")
    assert len(actions) == 1
    assert actions[0].action_type == ActionType.DIVIDEND


def test_calendar_multiple_actions():
    """여러 액션 추가"""
    calendar = CorporateActionCalendar()
    
    # 같은 날짜
    action1 = CorporateAction(
        symbol="005930",
        stock_name="삼성전자",
        action_type=ActionType.DIVIDEND,
        ex_date="20240301",
    )
    
    action2 = CorporateAction(
        symbol="000660",
        stock_name="SK하이닉스",
        action_type=ActionType.DIVIDEND,
        ex_date="20240301",
    )
    
    calendar.add_action(action1)
    calendar.add_action(action2)
    
    # 날짜별 조회 (2개)
    actions = calendar.get_actions_by_date("20240301")
    assert len(actions) == 2


def test_calendar_get_upcoming_actions():
    """향후 액션 조회"""
    calendar = CorporateActionCalendar()
    
    today = datetime.now(KST)
    tomorrow = today + timedelta(days=1)
    day_after = today + timedelta(days=2)
    
    # 내일 액션
    action1 = CorporateAction(
        symbol="005930",
        stock_name="삼성전자",
        action_type=ActionType.DIVIDEND,
        ex_date=tomorrow.strftime("%Y%m%d"),
    )
    
    # 모레 액션
    action2 = CorporateAction(
        symbol="000660",
        stock_name="SK하이닉스",
        action_type=ActionType.STOCK_SPLIT,
        ex_date=day_after.strftime("%Y%m%d"),
    )
    
    calendar.add_action(action1)
    calendar.add_action(action2)
    
    # 향후 3일 조회
    upcoming = calendar.get_upcoming_actions(days=3)
    assert len(upcoming) == 2


def test_calendar_statistics():
    """캘린더 통계"""
    calendar = CorporateActionCalendar()
    
    action1 = CorporateAction(
        symbol="005930",
        stock_name="삼성전자",
        action_type=ActionType.DIVIDEND,
        ex_date="20240301",
    )
    
    action2 = CorporateAction(
        symbol="000660",
        stock_name="SK하이닉스",
        action_type=ActionType.STOCK_SPLIT,
        ex_date="20240315",
    )
    
    calendar.add_action(action1)
    calendar.add_action(action2)
    
    stats = calendar.get_statistics()
    
    assert stats["total_actions"] == 2
    assert stats["total_dates"] == 2
    assert stats["total_symbols"] == 2
    assert stats["by_type"]["dividend"] == 1
    assert stats["by_type"]["stock_split"] == 1


# ============================================================================
# Test: NaverCorporateActionCrawler
# ============================================================================

@pytest.mark.asyncio
async def test_naver_crawler_parse_dividend():
    """배당 정보 파싱"""
    from bs4 import BeautifulSoup
    
    html = """
    <table class="per_table">
        <tr>
            <td>2023.12</td>
            <td>-</td>
            <td>-</td>
            <td>1,444</td>
        </tr>
        <tr>
            <td>2023.09</td>
            <td>-</td>
            <td>-</td>
            <td>361</td>
        </tr>
    </table>
    """
    
    soup = BeautifulSoup(html, "html.parser")
    
    config = CorporateActionConfig(
        target_action_types=[ActionType.DIVIDEND]
    )
    
    mock_session = MagicMock()
    crawler = NaverCorporateActionCrawler(mock_session, config)
    
    actions = crawler._parse_dividend_info(soup, "005930", "삼성전자")
    
    assert len(actions) == 2
    assert actions[0].dividend_amount == 1444.0
    assert actions[1].dividend_amount == 361.0


@pytest.mark.asyncio
async def test_naver_crawler_parse_split():
    """액면분할 정보 파싱"""
    from bs4 import BeautifulSoup
    
    html = """
    <div class="tb_line">
        <a href="/item/news_read.naver?article_id=xxx">
            액면분할 결정 (1:5)
        </a>
        <a href="/item/news_read.naver?article_id=yyy">
            정기주주총회 소집공고
        </a>
    </div>
    """
    
    soup = BeautifulSoup(html, "html.parser")
    
    config = CorporateActionConfig(
        target_action_types=[ActionType.STOCK_SPLIT]
    )
    
    mock_session = MagicMock()
    crawler = NaverCorporateActionCrawler(mock_session, config)
    
    actions = crawler._parse_split_info(soup, "035720", "카카오")
    
    assert len(actions) == 1
    assert actions[0].action_type == ActionType.STOCK_SPLIT
    assert "액면분할" in actions[0].description


@pytest.mark.asyncio
async def test_naver_crawler_fetch_timeout():
    """타임아웃 처리"""
    config = CorporateActionConfig()
    
    mock_session = MagicMock()
    # session.get() returns an async context manager, not a coroutine
    mock_ctx = AsyncMock()
    mock_ctx.__aenter__ = AsyncMock(side_effect=asyncio.TimeoutError())
    mock_ctx.__aexit__ = AsyncMock(return_value=False)
    mock_session.get = MagicMock(return_value=mock_ctx)
    
    crawler = NaverCorporateActionCrawler(mock_session, config)
    actions = await crawler.fetch_corporate_actions("005930", "삼성전자")
    
    assert actions == []


# ============================================================================
# Test: CorporateActionCrawler
# ============================================================================

@pytest.mark.asyncio
async def test_corporate_action_crawler_initialization():
    """크롤러 초기화"""
    config = CorporateActionConfig(
        target_symbols=["005930", "000660"]
    )
    
    crawler = CorporateActionCrawler(config)
    
    assert crawler.config.target_symbols == ["005930", "000660"]
    assert not crawler.is_running
    assert crawler.total_checks == 0
    assert crawler.total_actions_collected == 0


@pytest.mark.asyncio
async def test_corporate_action_crawler_fetch_once():
    """단일 조회"""
    config = CorporateActionConfig()
    
    crawler = CorporateActionCrawler(config)
    
    with patch.object(
        NaverCorporateActionCrawler,
        "fetch_corporate_actions",
        new_callable=AsyncMock,
    ) as mock_fetch:
        mock_fetch.return_value = [
            CorporateAction(
                symbol="005930",
                stock_name="삼성전자",
                action_type=ActionType.DIVIDEND,
                dividend_amount=1444.0,
            )
        ]
        
        actions = await crawler.fetch_once("005930")
        
        assert len(actions) == 1
        assert actions[0].dividend_amount == 1444.0


@pytest.mark.asyncio
async def test_corporate_action_crawler_callback():
    """콜백 호출"""
    config = CorporateActionConfig(
        target_symbols=["005930"]
    )
    
    collected_actions = []
    
    def callback(action):
        collected_actions.append(action)
    
    crawler = CorporateActionCrawler(config, callback=callback)
    
    with patch.object(
        NaverCorporateActionCrawler,
        "fetch_corporate_actions",
        new_callable=AsyncMock,
    ) as mock_fetch:
        mock_fetch.return_value = [
            CorporateAction(
                symbol="005930",
                stock_name="삼성전자",
                action_type=ActionType.DIVIDEND,
                dividend_amount=1444.0,
            )
        ]
        
        # 한 번 실행
        task = asyncio.create_task(crawler.start())
        
        await asyncio.sleep(0.5)
        
        await crawler.stop()
        
        try:
            await asyncio.wait_for(task, timeout=1.0)
        except asyncio.TimeoutError:
            pass
        
        # 콜백 호출 확인
        assert len(collected_actions) >= 1


@pytest.mark.asyncio
async def test_corporate_action_crawler_async_callback():
    """비동기 콜백 호출"""
    config = CorporateActionConfig(
        target_symbols=["005930"]
    )
    
    collected_actions = []
    
    async def async_callback(action):
        await asyncio.sleep(0.01)
        collected_actions.append(action)
    
    crawler = CorporateActionCrawler(config, callback=async_callback)
    
    with patch.object(
        NaverCorporateActionCrawler,
        "fetch_corporate_actions",
        new_callable=AsyncMock,
    ) as mock_fetch:
        mock_fetch.return_value = [
            CorporateAction(
                symbol="005930",
                stock_name="삼성전자",
                action_type=ActionType.DIVIDEND,
            )
        ]
        
        task = asyncio.create_task(crawler.start())
        
        await asyncio.sleep(0.5)
        
        await crawler.stop()
        
        try:
            await asyncio.wait_for(task, timeout=1.0)
        except asyncio.TimeoutError:
            pass
        
        assert len(collected_actions) >= 1


@pytest.mark.asyncio
async def test_corporate_action_crawler_statistics():
    """통계"""
    config = CorporateActionConfig(
        target_symbols=["005930"]
    )
    
    crawler = CorporateActionCrawler(config)
    
    # 액션 추가
    action = CorporateAction(
        symbol="005930",
        stock_name="삼성전자",
        action_type=ActionType.DIVIDEND,
        ex_date="20240301",
    )
    
    crawler.calendar.add_action(action)
    crawler.total_actions_collected = 1
    
    stats = crawler.get_statistics()
    
    assert stats["is_running"] == False
    assert stats["total_actions_collected"] == 1
    assert stats["calendar_statistics"]["total_actions"] == 1


# ============================================================================
# Test: Integration
# ============================================================================

@pytest.mark.asyncio
async def test_realistic_corporate_action_crawling():
    """실전 기업 액션 크롤링"""
    config = CorporateActionConfig(
        target_symbols=["005930", "000660"],
        check_interval_seconds=0.1,
    )
    
    collected_actions = []
    
    def callback(action):
        collected_actions.append(action)
    
    crawler = CorporateActionCrawler(config, callback=callback)
    
    # Mock 데이터
    with patch.object(
        NaverCorporateActionCrawler,
        "fetch_corporate_actions",
        new_callable=AsyncMock,
    ) as mock_fetch:
        # 삼성전자: 배당
        # SK하이닉스: 분할
        def side_effect(symbol, stock_name):
            if symbol == "005930":
                return [
                    CorporateAction(
                        symbol="005930",
                        stock_name="삼성전자",
                        action_type=ActionType.DIVIDEND,
                        dividend_amount=1444.0,
                        ex_date="20240301",
                    )
                ]
            elif symbol == "000660":
                return [
                    CorporateAction(
                        symbol="000660",
                        stock_name="SK하이닉스",
                        action_type=ActionType.STOCK_SPLIT,
                        split_ratio="1:2",
                        ex_date="20240315",
                    )
                ]
            return []
        
        mock_fetch.side_effect = side_effect
        
        # 크롤러 실행
        task = asyncio.create_task(crawler.start())
        
        await asyncio.sleep(1.0)
        
        await crawler.stop()
        
        try:
            await asyncio.wait_for(task, timeout=1.0)
        except asyncio.TimeoutError:
            pass
        
        # 2개 종목 수집 확인
        assert len(collected_actions) >= 2
        
        # 삼성전자 배당
        dividend_actions = [
            a for a in collected_actions
            if a.action_type == ActionType.DIVIDEND
        ]
        assert len(dividend_actions) >= 1
        
        # SK하이닉스 분할
        split_actions = [
            a for a in collected_actions
            if a.action_type == ActionType.STOCK_SPLIT
        ]
        assert len(split_actions) >= 1


@pytest.mark.asyncio
async def test_multiple_action_types():
    """여러 액션 유형 수집"""
    config = CorporateActionConfig(
        target_symbols=["005930"],
        target_action_types=[
            ActionType.DIVIDEND,
            ActionType.STOCK_SPLIT,
            ActionType.RIGHTS_OFFERING,
        ],
        check_interval_seconds=0.1,
    )
    
    collected_actions = []
    
    def callback(action):
        collected_actions.append(action)
    
    crawler = CorporateActionCrawler(config, callback=callback)
    
    with patch.object(
        NaverCorporateActionCrawler,
        "fetch_corporate_actions",
        new_callable=AsyncMock,
    ) as mock_fetch:
        mock_fetch.return_value = [
            CorporateAction(
                symbol="005930",
                stock_name="삼성전자",
                action_type=ActionType.DIVIDEND,
                dividend_amount=1444.0,
            ),
            CorporateAction(
                symbol="005930",
                stock_name="삼성전자",
                action_type=ActionType.STOCK_SPLIT,
                split_ratio="1:5",
            ),
        ]
        
        task = asyncio.create_task(crawler.start())
        
        await asyncio.sleep(0.5)
        
        await crawler.stop()
        
        try:
            await asyncio.wait_for(task, timeout=1.0)
        except asyncio.TimeoutError:
            pass
        
        # 2개 유형 모두 수집
        assert len(collected_actions) >= 2
        
        action_types = {a.action_type for a in collected_actions}
        assert ActionType.DIVIDEND in action_types
        assert ActionType.STOCK_SPLIT in action_types


@pytest.mark.asyncio
async def test_calendar_integration():
    """캘린더 통합"""
    config = CorporateActionConfig(
        target_symbols=["005930"]
    )
    
    crawler = CorporateActionCrawler(config)
    
    with patch.object(
        NaverCorporateActionCrawler,
        "fetch_corporate_actions",
        new_callable=AsyncMock,
    ) as mock_fetch:
        mock_fetch.return_value = [
            CorporateAction(
                symbol="005930",
                stock_name="삼성전자",
                action_type=ActionType.DIVIDEND,
                ex_date="20240301",
            )
        ]
        
        task = asyncio.create_task(crawler.start())
        
        await asyncio.sleep(0.5)
        
        await crawler.stop()
        
        try:
            await asyncio.wait_for(task, timeout=1.0)
        except asyncio.TimeoutError:
            pass
        
        # 캘린더 조회
        actions = crawler.calendar.get_actions_by_date("20240301")
        assert len(actions) >= 1
        
        actions = crawler.calendar.get_actions_by_symbol("005930")
        assert len(actions) >= 1


# ============================================================================
# Test: Edge Cases
# ============================================================================

@pytest.mark.asyncio
async def test_empty_target_symbols():
    """빈 종목 리스트"""
    config = CorporateActionConfig(
        target_symbols=[]
    )
    
    crawler = CorporateActionCrawler(config)
    
    # 실행해도 에러 없음
    task = asyncio.create_task(crawler.start())
    
    await asyncio.sleep(0.2)
    
    await crawler.stop()
    
    try:
        await asyncio.wait_for(task, timeout=1.0)
    except asyncio.TimeoutError:
        pass
    
    assert crawler.total_actions_collected == 0


@pytest.mark.asyncio
async def test_callback_exception_handling():
    """콜백 예외 처리"""
    config = CorporateActionConfig(
        target_symbols=["005930"]
    )
    
    def bad_callback(action):
        raise ValueError("Callback error")
    
    crawler = CorporateActionCrawler(config, callback=bad_callback)
    
    with patch.object(
        NaverCorporateActionCrawler,
        "fetch_corporate_actions",
        new_callable=AsyncMock,
    ) as mock_fetch:
        mock_fetch.return_value = [
            CorporateAction(
                symbol="005930",
                stock_name="삼성전자",
                action_type=ActionType.DIVIDEND,
            )
        ]
        
        task = asyncio.create_task(crawler.start())
        
        await asyncio.sleep(0.5)
        
        await crawler.stop()
        
        try:
            await asyncio.wait_for(task, timeout=1.0)
        except asyncio.TimeoutError:
            pass
        
        # 예외에도 불구하고 액션 수집됨
        assert crawler.total_actions_collected >= 1


@pytest.mark.asyncio
async def test_no_callback():
    """콜백 없음"""
    config = CorporateActionConfig(
        target_symbols=["005930"]
    )
    
    crawler = CorporateActionCrawler(config, callback=None)
    
    with patch.object(
        NaverCorporateActionCrawler,
        "fetch_corporate_actions",
        new_callable=AsyncMock,
    ) as mock_fetch:
        mock_fetch.return_value = [
            CorporateAction(
                symbol="005930",
                stock_name="삼성전자",
                action_type=ActionType.DIVIDEND,
            )
        ]
        
        task = asyncio.create_task(crawler.start())
        
        await asyncio.sleep(0.5)
        
        await crawler.stop()
        
        try:
            await asyncio.wait_for(task, timeout=1.0)
        except asyncio.TimeoutError:
            pass
        
        # 콜백 없어도 수집됨
        assert crawler.total_actions_collected >= 1


# ============================================================================
# Test: Factory
# ============================================================================

def test_create_corporate_action_crawler():
    """팩토리 함수"""
    crawler = create_corporate_action_crawler(
        target_symbols=["005930", "000660"],
        target_action_types=[ActionType.DIVIDEND, ActionType.STOCK_SPLIT],
        check_interval_seconds=1800,
        callback=None,
    )
    
    assert crawler.config.target_symbols == ["005930", "000660"]
    assert len(crawler.config.target_action_types) == 2
    assert crawler.config.check_interval_seconds == 1800


def test_factory_defaults():
    """팩토리 기본값"""
    crawler = create_corporate_action_crawler(
        target_symbols=["005930"]
    )
    
    assert crawler.config.target_symbols == ["005930"]
    assert ActionType.DIVIDEND in crawler.config.target_action_types
    assert crawler.config.check_interval_seconds == 3600
