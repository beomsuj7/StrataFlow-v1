"""
Sentiment Analysis Crawler Tests

감성 분석 크롤러의 포괄적인 테스트:
1. 네이버 토론방 크롤링
2. 네이버 뉴스 크롤링
3. 감성 분석 (긍정/부정/중립)
4. 키워드 추출
"""

import pytest
import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from crawler.app.collectors.sentiment_analysis import (
    SentimentCrawler,
    SentimentCrawlerConfig,
    SimpleSentimentAnalyzer,
    SentimentType,
    SentimentData,
    SourceType,
    NaverDiscussionCrawler,
    NaverNewsCrawler,
    create_sentiment_crawler,
)


class TestSentimentType:
    """감성 유형 테스트"""
    
    def test_sentiment_types(self):
        """감성 유형 정의"""
        assert SentimentType.POSITIVE.value == "positive"
        assert SentimentType.NEGATIVE.value == "negative"
        assert SentimentType.NEUTRAL.value == "neutral"


class TestSourceType:
    """소스 유형 테스트"""
    
    def test_source_types(self):
        """소스 유형 정의"""
        assert SourceType.NAVER_DISCUSSION.value == "naver_discussion"
        assert SourceType.NAVER_NEWS.value == "naver_news"
        assert SourceType.DAUM_NEWS.value == "daum_news"


class TestSentimentData:
    """감성 데이터 테스트"""
    
    def test_initialization(self):
        """초기화"""
        data = SentimentData(
            source_type=SourceType.NAVER_DISCUSSION,
            symbol="005930",
            stock_name="삼성전자",
            title="삼성전자 주가 전망",
            content="좋은 실적 예상",
        )
        
        assert data.symbol == "005930"
        assert data.stock_name == "삼성전자"
        assert data.title == "삼성전자 주가 전망"
        assert data.collected_at is not None
    
    def test_sentiment_fields(self):
        """감성 필드"""
        data = SentimentData(
            source_type=SourceType.NAVER_NEWS,
            symbol="005930",
            stock_name="삼성전자",
            title="삼성전자 뉴스",
            content="내용",
            sentiment=SentimentType.POSITIVE,
            sentiment_score=0.8,
        )
        
        assert data.sentiment == SentimentType.POSITIVE
        assert data.sentiment_score == 0.8


class TestSimpleSentimentAnalyzer:
    """간단한 감성 분석기 테스트"""
    
    def test_positive_sentiment(self):
        """긍정 감성"""
        data = SentimentData(
            source_type=SourceType.NAVER_DISCUSSION,
            symbol="005930",
            stock_name="삼성전자",
            title="삼성전자 실적 호조",
            content="주가 상승 예상, 매출 증가, 실적 개선",
        )
        
        analyzed = SimpleSentimentAnalyzer.analyze(data)
        
        assert analyzed.sentiment == SentimentType.POSITIVE
        assert analyzed.sentiment_score > 0
    
    def test_negative_sentiment(self):
        """부정 감성"""
        data = SentimentData(
            source_type=SourceType.NAVER_DISCUSSION,
            symbol="005930",
            stock_name="삼성전자",
            title="삼성전자 실적 악화",
            content="주가 하락 우려, 매출 감소, 적자 위험",
        )
        
        analyzed = SimpleSentimentAnalyzer.analyze(data)
        
        assert analyzed.sentiment == SentimentType.NEGATIVE
        assert analyzed.sentiment_score < 0
    
    def test_neutral_sentiment(self):
        """중립 감성"""
        data = SentimentData(
            source_type=SourceType.NAVER_DISCUSSION,
            symbol="005930",
            stock_name="삼성전자",
            title="삼성전자 주주총회",
            content="정기 주주총회가 개최됩니다",
        )
        
        analyzed = SimpleSentimentAnalyzer.analyze(data)
        
        assert analyzed.sentiment == SentimentType.NEUTRAL
        assert analyzed.sentiment_score == 0.0
    
    def test_mixed_sentiment(self):
        """혼합 감성 (긍정 + 부정)"""
        data = SentimentData(
            source_type=SourceType.NAVER_DISCUSSION,
            symbol="005930",
            stock_name="삼성전자",
            title="삼성전자 실적 호조하지만 우려도",
            content="매출은 증가했으나 영업이익은 감소",
        )
        
        analyzed = SimpleSentimentAnalyzer.analyze(data)
        
        # 긍정(증가, 호조) vs 부정(감소, 우려)
        assert analyzed.sentiment is not None
        assert abs(analyzed.sentiment_score) < 1.0


class TestSentimentCrawlerConfig:
    """크롤러 설정 테스트"""
    
    def test_initialization(self):
        """초기화"""
        config = SentimentCrawlerConfig(
            target_symbols=["005930", "000660"],
        )
        
        assert len(config.target_symbols) == 2
        assert config.check_interval_seconds == 300
        assert config.enable_naver_discussion is True
        assert config.enable_naver_news is True
    
    def test_custom_settings(self):
        """커스텀 설정"""
        config = SentimentCrawlerConfig(
            target_symbols=["005930"],
            enable_naver_discussion=True,
            enable_naver_news=False,
            check_interval_seconds=60,
            max_items_per_check=20,
        )
        
        assert config.enable_naver_discussion is True
        assert config.enable_naver_news is False
        assert config.check_interval_seconds == 60
        assert config.max_items_per_check == 20


class TestNaverDiscussionCrawler:
    """네이버 토론방 크롤러 테스트"""
    
    @pytest.mark.asyncio
    async def test_parse_date_full_format(self):
        """날짜 파싱 - 전체 형식"""
        config = SentimentCrawlerConfig()
        
        # Mock session (실제 사용하지 않음)
        session = AsyncMock()
        crawler = NaverDiscussionCrawler(session, config)
        
        date = crawler._parse_date("2024.02.06")
        
        assert date is not None
        assert date.year == 2024
        assert date.month == 2
        assert date.day == 6
    
    @pytest.mark.asyncio
    async def test_parse_date_short_format(self):
        """날짜 파싱 - 짧은 형식"""
        config = SentimentCrawlerConfig()
        session = AsyncMock()
        crawler = NaverDiscussionCrawler(session, config)
        
        date = crawler._parse_date("02.06")
        
        assert date is not None
        assert date.year == datetime.now().year
        assert date.month == 2
        assert date.day == 6
    
    @pytest.mark.asyncio
    async def test_parse_date_invalid(self):
        """날짜 파싱 - 유효하지 않음"""
        config = SentimentCrawlerConfig()
        session = AsyncMock()
        crawler = NaverDiscussionCrawler(session, config)
        
        date = crawler._parse_date("invalid")
        
        assert date is None


class TestSentimentCrawler:
    """감성 크롤러 테스트"""
    
    @pytest.mark.asyncio
    async def test_initialization(self):
        """초기화"""
        config = SentimentCrawlerConfig(
            target_symbols=["005930"],
        )
        crawler = SentimentCrawler(config)
        
        assert crawler.is_running is False
        assert crawler.total_checks == 0
        assert crawler.total_data_collected == 0
    
    @pytest.mark.asyncio
    async def test_stock_name_mapping(self):
        """종목명 매핑"""
        config = SentimentCrawlerConfig(target_symbols=["005930"])
        crawler = SentimentCrawler(config)
        
        name = crawler._get_stock_name("005930")
        
        assert name == "삼성전자"
    
    @pytest.mark.asyncio
    async def test_process_data_with_analysis(self):
        """데이터 처리 및 분석"""
        config = SentimentCrawlerConfig(target_symbols=["005930"])
        
        processed_data = []
        
        def callback(data: SentimentData):
            processed_data.append(data)
        
        crawler = SentimentCrawler(config, callback=callback)
        
        # 원본 데이터
        data_list = [
            SentimentData(
                source_type=SourceType.NAVER_DISCUSSION,
                symbol="005930",
                stock_name="삼성전자",
                title="실적 호조",
                content="매출 증가, 주가 상승 예상",
            ),
        ]
        
        await crawler._process_data(data_list)
        
        # 콜백 호출 확인
        assert len(processed_data) == 1
        
        # 감성 분석 결과 확인
        assert processed_data[0].sentiment is not None
        assert processed_data[0].sentiment_score is not None
    
    @pytest.mark.asyncio
    async def test_async_callback(self):
        """비동기 콜백"""
        config = SentimentCrawlerConfig(target_symbols=["005930"])
        
        processed_data = []
        
        async def async_callback(data: SentimentData):
            await asyncio.sleep(0.01)
            processed_data.append(data)
        
        crawler = SentimentCrawler(config, callback=async_callback)
        
        data_list = [
            SentimentData(
                source_type=SourceType.NAVER_NEWS,
                symbol="005930",
                stock_name="삼성전자",
                title="뉴스",
                content="내용",
            ),
        ]
        
        await crawler._process_data(data_list)
        
        assert len(processed_data) == 1
    
    @pytest.mark.asyncio
    async def test_statistics(self):
        """통계"""
        config = SentimentCrawlerConfig(target_symbols=["005930"])
        crawler = SentimentCrawler(config)
        
        # 데이터 처리 시뮬레이션
        data_list = [
            SentimentData(
                source_type=SourceType.NAVER_DISCUSSION,
                symbol="005930",
                stock_name="삼성전자",
                title=f"게시글 {i}",
                content="내용",
            )
            for i in range(5)
        ]
        
        await crawler._process_data(data_list)
        
        stats = crawler.get_statistics()
        
        assert stats["total_data_collected"] == 5
        assert stats["is_running"] is False


class TestIntegrationScenarios:
    """통합 시나리오 테스트"""
    
    @pytest.mark.asyncio
    async def test_multi_source_crawling(self):
        """다중 소스 크롤링"""
        config = SentimentCrawlerConfig(
            target_symbols=["005930"],
            enable_naver_discussion=True,
            enable_naver_news=True,
        )
        
        collected_data = []
        
        async def callback(data: SentimentData):
            collected_data.append(data)
        
        crawler = SentimentCrawler(config, callback=callback)
        
        # Mock 데이터
        discussion_data = [
            SentimentData(
                source_type=SourceType.NAVER_DISCUSSION,
                symbol="005930",
                stock_name="삼성전자",
                title="토론방 글",
                content="실적 호조",
            ),
        ]
        
        news_data = [
            SentimentData(
                source_type=SourceType.NAVER_NEWS,
                symbol="005930",
                stock_name="삼성전자",
                title="뉴스 기사",
                content="매출 증가",
            ),
        ]
        
        # 처리
        await crawler._process_data(discussion_data)
        await crawler._process_data(news_data)
        
        # 두 소스 모두 수집
        assert len(collected_data) == 2
        assert collected_data[0].source_type == SourceType.NAVER_DISCUSSION
        assert collected_data[1].source_type == SourceType.NAVER_NEWS
    
    @pytest.mark.asyncio
    async def test_sentiment_distribution(self):
        """감성 분포"""
        config = SentimentCrawlerConfig(target_symbols=["005930"])
        
        sentiments = []
        
        def callback(data: SentimentData):
            sentiments.append(data.sentiment)
        
        crawler = SentimentCrawler(config, callback=callback)
        
        # 다양한 감성의 데이터
        data_list = [
            SentimentData(
                source_type=SourceType.NAVER_DISCUSSION,
                symbol="005930",
                stock_name="삼성전자",
                title="실적 호조",
                content="매출 급등, 주가 상승",
            ),
            SentimentData(
                source_type=SourceType.NAVER_DISCUSSION,
                symbol="005930",
                stock_name="삼성전자",
                title="실적 악화",
                content="매출 급락, 주가 하락",
            ),
            SentimentData(
                source_type=SourceType.NAVER_DISCUSSION,
                symbol="005930",
                stock_name="삼성전자",
                title="공시",
                content="정기 공시",
            ),
        ]
        
        await crawler._process_data(data_list)
        
        # 긍정/부정/중립 모두 포함
        assert SentimentType.POSITIVE in sentiments
        assert SentimentType.NEGATIVE in sentiments
        assert SentimentType.NEUTRAL in sentiments


class TestEdgeCases:
    """엣지 케이스 테스트"""
    
    @pytest.mark.asyncio
    async def test_empty_target_symbols(self):
        """빈 타겟 심볼"""
        config = SentimentCrawlerConfig(target_symbols=[])
        crawler = SentimentCrawler(config)
        
        stats = crawler.get_statistics()
        
        assert stats["total_checks"] == 0
    
    @pytest.mark.asyncio
    async def test_callback_exception_handling(self):
        """콜백 예외 처리"""
        config = SentimentCrawlerConfig(target_symbols=["005930"])
        
        def failing_callback(data: SentimentData):
            raise ValueError("Callback error")
        
        crawler = SentimentCrawler(config, callback=failing_callback)
        
        data_list = [
            SentimentData(
                source_type=SourceType.NAVER_DISCUSSION,
                symbol="005930",
                stock_name="삼성전자",
                title="테스트",
                content="내용",
            ),
        ]
        
        # 예외 발생해도 계속 진행
        await crawler._process_data(data_list)
        
        assert crawler.total_data_collected == 1
    
    @pytest.mark.asyncio
    async def test_no_callback(self):
        """콜백 없음"""
        config = SentimentCrawlerConfig(target_symbols=["005930"])
        crawler = SentimentCrawler(config, callback=None)
        
        data_list = [
            SentimentData(
                source_type=SourceType.NAVER_DISCUSSION,
                symbol="005930",
                stock_name="삼성전자",
                title="테스트",
                content="내용",
            ),
        ]
        
        # 콜백 없어도 정상 동작
        await crawler._process_data(data_list)
        
        assert crawler.total_data_collected == 1


class TestFactory:
    """팩토리 함수 테스트"""
    
    def test_create_sentiment_crawler(self):
        """팩토리 함수로 생성"""
        crawler = create_sentiment_crawler(
            target_symbols=["005930", "000660"],
            enable_naver_discussion=True,
            enable_naver_news=False,
            check_interval_seconds=60,
        )
        
        assert len(crawler.config.target_symbols) == 2
        assert crawler.config.enable_naver_discussion is True
        assert crawler.config.enable_naver_news is False
        assert crawler.config.check_interval_seconds == 60
    
    def test_factory_defaults(self):
        """팩토리 기본값"""
        crawler = create_sentiment_crawler(
            target_symbols=["005930"],
        )
        
        assert crawler.config.enable_naver_discussion is True
        assert crawler.config.enable_naver_news is True
        assert crawler.config.check_interval_seconds == 300


# ============================================
# NaverNewsCrawler Mock Response Tests (A7.2)
# ============================================


class TestNaverNewsCrawlerParsing:
    """네이버 뉴스 크롤러 HTML 파싱 테스트"""

    MOCK_HTML = """
    <html><body>
    <div class="news_area">
      <a class="news_tit" href="https://example.com/article1">삼성전자 호실적</a>
      <div class="news_dsc">반도체 매출 증가로 영업이익 급등</div>
      <div class="info_group"><a class="info press">한국경제</a></div>
    </div>
    <div class="news_area">
      <a class="news_tit" href="https://example.com/article2">삼성전자 AI투자</a>
      <div class="news_dsc">AI 반도체 투자 확대</div>
      <div class="info_group"><a class="info press">매일경제</a></div>
    </div>
    </body></html>
    """

    @pytest.mark.asyncio
    async def test_fetch_news_parses_articles(self):
        """네이버 뉴스 HTML 파싱 -- 기사 2건 추출"""
        config = SentimentCrawlerConfig(target_symbols=["005930"], max_items_per_check=10)

        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.text = AsyncMock(return_value=self.MOCK_HTML)
        mock_response.__aenter__ = AsyncMock(return_value=mock_response)
        mock_response.__aexit__ = AsyncMock(return_value=False)

        mock_session = MagicMock()
        mock_session.get = MagicMock(return_value=mock_response)

        crawler = NaverNewsCrawler(session=mock_session, config=config)
        result = await crawler.fetch_news("005930", "삼성전자")

        assert len(result) == 2
        assert result[0].title == "삼성전자 호실적"
        assert result[0].source_type == SourceType.NAVER_NEWS
        assert result[0].symbol == "005930"
        assert result[0].url == "https://example.com/article1"
        assert result[0].author == "한국경제"
        assert result[1].title == "삼성전자 AI투자"
        assert result[1].author == "매일경제"

    @pytest.mark.asyncio
    async def test_fetch_news_handles_http_error(self):
        """HTTP 에러 시 빈 리스트 반환"""
        config = SentimentCrawlerConfig(target_symbols=["005930"])

        mock_response = AsyncMock()
        mock_response.status = 503
        mock_response.__aenter__ = AsyncMock(return_value=mock_response)
        mock_response.__aexit__ = AsyncMock(return_value=False)

        mock_session = MagicMock()
        mock_session.get = MagicMock(return_value=mock_response)

        crawler = NaverNewsCrawler(session=mock_session, config=config)
        result = await crawler.fetch_news("005930", "삼성전자")

        assert result == []

    @pytest.mark.asyncio
    async def test_fetch_news_handles_timeout(self):
        """타임아웃 시 빈 리스트 반환"""
        config = SentimentCrawlerConfig(target_symbols=["005930"], request_timeout=1)

        mock_session = MagicMock()
        mock_session.get = MagicMock(side_effect=asyncio.TimeoutError())

        crawler = NaverNewsCrawler(session=mock_session, config=config)
        result = await crawler.fetch_news("005930", "삼성전자")

        assert result == []

    @pytest.mark.asyncio
    async def test_fetch_news_empty_html(self):
        """빈 HTML -- 기사 없음"""
        config = SentimentCrawlerConfig(target_symbols=["005930"])

        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.text = AsyncMock(return_value="<html><body></body></html>")
        mock_response.__aenter__ = AsyncMock(return_value=mock_response)
        mock_response.__aexit__ = AsyncMock(return_value=False)

        mock_session = MagicMock()
        mock_session.get = MagicMock(return_value=mock_response)

        crawler = NaverNewsCrawler(session=mock_session, config=config)
        result = await crawler.fetch_news("005930", "삼성전자")

        assert result == []


# ============================================
# HybridSentimentAnalyzer Tests (A7.2)
# ============================================


class TestHybridSentimentAnalyzer:
    """HybridSentimentAnalyzer 키워드 폴백 테스트"""

    def _make_analyzer(self):
        """트랜스포머 없이 키워드 폴백만 사용하는 분석기"""
        from crawler.app.collectors.sentiment_analysis import HybridSentimentAnalyzer
        return HybridSentimentAnalyzer(use_transformer=False)

    def test_keyword_positive(self):
        """긍정 키워드 -> 긍정 판정"""
        analyzer = self._make_analyzer()
        data = SentimentData(
            source_type=SourceType.NAVER_NEWS,
            symbol="005930", stock_name="삼성전자",
            title="신고가 돌파", content="삼성전자 상승 강세 지속",
        )
        result = analyzer.analyze(data)
        assert result.sentiment == SentimentType.POSITIVE
        assert result.sentiment_score is not None and result.sentiment_score > 0

    def test_keyword_negative(self):
        """부정 키워드 -> 부정 판정"""
        analyzer = self._make_analyzer()
        data = SentimentData(
            source_type=SourceType.NAVER_NEWS,
            symbol="005930", stock_name="삼성전자",
            title="주가 폭락", content="하락 리스크 급락 위기",
        )
        result = analyzer.analyze(data)
        assert result.sentiment == SentimentType.NEGATIVE
        assert result.sentiment_score is not None and result.sentiment_score < 0

    def test_keyword_neutral(self):
        """중립 내용 -> 중립 판정"""
        analyzer = self._make_analyzer()
        data = SentimentData(
            source_type=SourceType.NAVER_NEWS,
            symbol="005930", stock_name="삼성전자",
            title="정기 공시", content="정기 보고서 제출",
        )
        result = analyzer.analyze(data)
        assert result.sentiment == SentimentType.NEUTRAL

    def test_predict_with_details_positive(self):
        """predict_with_details 긍정 텍스트"""
        analyzer = self._make_analyzer()
        result = analyzer.predict_with_details("삼성전자 상승 강세")
        assert "positive_prob" in result
        assert result["positive_prob"] > result["negative_prob"]

    def test_predict_with_details_negative(self):
        """predict_with_details 부정 텍스트"""
        analyzer = self._make_analyzer()
        result = analyzer.predict_with_details("급락 하락 위기")
        assert result["negative_prob"] > result["positive_prob"]

    def test_predict_with_details_neutral(self):
        """predict_with_details 중립 텍스트"""
        analyzer = self._make_analyzer()
        result = analyzer.predict_with_details("회의 개최 안건 논의")
        assert result["neutral_prob"] >= result["positive_prob"]
        assert result["neutral_prob"] >= result["negative_prob"]


# ============================================
# SentimentCrawler E2E Flow Tests (A7.2)
# ============================================


class TestSentimentCrawlerE2EFlow:
    """SentimentCrawler 다중 심볼 E2E 흐름 테스트"""

    @pytest.mark.asyncio
    async def test_multi_symbol_process_flow(self):
        """다중 심볼 데이터 처리 E2E"""
        config = SentimentCrawlerConfig(target_symbols=["005930", "000660"])
        collected = []

        def callback(data: SentimentData):
            collected.append(data)

        crawler = SentimentCrawler(config, callback=callback)

        # 삼성전자 데이터
        samsung_data = [
            SentimentData(
                source_type=SourceType.NAVER_NEWS,
                symbol="005930", stock_name="삼성전자",
                title="삼성전자 실적 호조", content="매출 급등 상승",
            ),
            SentimentData(
                source_type=SourceType.NAVER_DISCUSSION,
                symbol="005930", stock_name="삼성전자",
                title="삼성전자 하락", content="하락세 지속 약세",
            ),
        ]
        # SK하이닉스 데이터
        sk_data = [
            SentimentData(
                source_type=SourceType.NAVER_NEWS,
                symbol="000660", stock_name="SK하이닉스",
                title="HBM 수혜 기대", content="AI 반도체 수혜 성장",
            ),
        ]

        await crawler._process_data(samsung_data)
        await crawler._process_data(sk_data)

        assert len(collected) == 3
        assert crawler.total_data_collected == 3

        symbols = {d.symbol for d in collected}
        assert symbols == {"005930", "000660"}

        # All items should have sentiment assigned
        for d in collected:
            assert d.sentiment is not None
            assert d.sentiment_score is not None

    @pytest.mark.asyncio
    async def test_large_batch_processing(self):
        """대용량 배치 처리"""
        config = SentimentCrawlerConfig(target_symbols=["005930"])
        collected = []

        def callback(data: SentimentData):
            collected.append(data)

        crawler = SentimentCrawler(config, callback=callback)

        data_list = [
            SentimentData(
                source_type=SourceType.NAVER_DISCUSSION,
                symbol="005930", stock_name="삼성전자",
                title=f"게시글 {i}", content=f"테스트 내용 {i}",
            )
            for i in range(150)
        ]

        await crawler._process_data(data_list)

        assert len(collected) == 150
        assert crawler.total_data_collected == 150

    @pytest.mark.asyncio
    async def test_mixed_callback_errors_dont_block(self):
        """일부 콜백 에러가 나머지를 차단하지 않음"""
        config = SentimentCrawlerConfig(target_symbols=["005930"])
        call_count = 0

        def flaky_callback(data: SentimentData):
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                raise RuntimeError("Flaky error on item 2")

        crawler = SentimentCrawler(config, callback=flaky_callback)

        data_list = [
            SentimentData(
                source_type=SourceType.NAVER_DISCUSSION,
                symbol="005930", stock_name="삼성전자",
                title=f"게시글 {i}", content="내용",
            )
            for i in range(5)
        ]

        await crawler._process_data(data_list)

        # All 5 should be counted as collected regardless of callback errors
        assert crawler.total_data_collected == 5
