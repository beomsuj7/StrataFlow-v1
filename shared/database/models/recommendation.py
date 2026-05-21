"""
Stock Recommendation Models

일간 종목 추천 파이프라인 결과 저장.
Step1(DART+뉴스) -> Step2(KR-FinBert 1차필터) -> Step3(LLM 심층분석) -> Step4(스코어링+리스크) -> Top30
"""
from datetime import datetime
from shared.core.timezone import KST


def _now_kst() -> datetime:
    """Return timezone-aware KST datetime for TIMESTAMPTZ columns."""
    return datetime.now(KST)


from sqlalchemy import (
    Column,
    Integer,
    String,
    Date,
    DateTime,
    Text,
    NUMERIC,
    JSON,
    Boolean,
    Index,
    UniqueConstraint,
    func,
)
from .base import Base


class StockRecommendationModel(Base):
    """
    일간 추천 종목 (Top 30)

    Pipeline 결과를 run_date + rank 기준으로 저장.
    Total Score = (DART점수 * 0.5) + (LLM호재강도 * 0.3) + (거래량비율 * 0.2)
    """

    __tablename__ = "stock_recommendations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_date = Column(Date, nullable=False, index=True)
    rank = Column(Integer, nullable=False)  # 1-30
    symbol = Column(String(20), nullable=False, index=True)
    name = Column(String(200), nullable=False)

    # -- Scoring --
    total_score = Column(NUMERIC(8, 4), nullable=False)
    dart_score = Column(NUMERIC(8, 4), default=0)  # 0-10
    llm_strength = Column(NUMERIC(8, 4), default=0)  # 1-10 (LLM이 평가한 호재 강도)
    volume_ratio = Column(NUMERIC(10, 4), default=0)  # current_vol / avg_vol

    # -- LLM 분석 결과 --
    summary = Column(Text)  # 3줄 핵심 요약
    keywords = Column(JSON)  # 핵심 키워드 3개  e.g. ["수주", "신사업", "흑자전환"]
    catalyst_strength = Column(Integer)  # LLM이 판단한 호재 강도 (1-10)

    # -- 소스 참조 --
    dart_disclosure_ids = Column(JSON)  # list of DART disclosure IDs
    news_article_ids = Column(JSON)  # list of news_articles.id

    # -- 종목 정보 (스냅샷) --
    market_cap = Column(NUMERIC(20, 2))
    current_price = Column(NUMERIC(12, 2))
    price_change_pct = Column(NUMERIC(8, 4))  # 당일 등락률

    # -- 1차 필터 정보 --
    positive_prob = Column(NUMERIC(6, 4))  # KR-FinBert-SC positive class 확률

    # -- 리스크 --
    passed_risk_filter = Column(Boolean, default=True)

    # -- AI 앙상블 스코어 --
    ensemble_total = Column(NUMERIC(8, 4))      # 0-100 종합 AI 점수
    ensemble_action = Column(String(20))         # strong_buy/buy/hold/sell/strong_sell
    ensemble_confidence = Column(NUMERIC(6, 4))  # 0-1 신뢰도
    ensemble_risk_flags = Column(Text)           # JSON 배열 문자열
    ensemble_ml_score = Column(NUMERIC(8, 4))    # ML 모델 점수
    ensemble_ts_score = Column(NUMERIC(8, 4))    # 시계열 점수
    ensemble_anomaly_score = Column(NUMERIC(8, 4))  # 이상 탐지 점수
    ensemble_tech_score = Column(NUMERIC(8, 4))  # 기술적 분석 점수
    ensemble_sd_score = Column(NUMERIC(8, 4))    # 공급/수요 점수
    ensemble_sent_score = Column(NUMERIC(8, 4))  # 감성 분석 점수

    # -- 메타 --
    created_at = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("run_date", "rank", name="uq_recommendation_date_rank"),
        Index("idx_recommendation_date_symbol", "run_date", "symbol"),
    )

    def __repr__(self) -> str:
        return (
            f"<StockRecommendation(date={self.run_date}, rank={self.rank}, "
            f"symbol={self.symbol}, score={self.total_score})>"
        )


class PipelineRunLogModel(Base):
    """
    파이프라인 실행 로그

    각 실행의 통계와 상태를 기록.
    """

    __tablename__ = "pipeline_run_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_date = Column(Date, nullable=False, index=True)
    started_at = Column(DateTime(timezone=True), nullable=False)
    finished_at = Column(DateTime(timezone=True))
    status = Column(String(20), default="running")  # running / completed / failed

    # -- 통계 --
    total_news_collected = Column(Integer, default=0)
    total_dart_collected = Column(Integer, default=0)
    passed_sentiment_filter = Column(Integer, default=0)
    passed_risk_filter = Column(Integer, default=0)
    final_recommendations = Column(Integer, default=0)

    # -- LLM 사용량 --
    llm_calls = Column(Integer, default=0)
    llm_tokens_used = Column(Integer, default=0)

    # -- 에러 --
    error_message = Column(Text)

    created_at = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now())
