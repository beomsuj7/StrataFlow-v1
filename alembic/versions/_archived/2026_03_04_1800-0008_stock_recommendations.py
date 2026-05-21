"""Add stock recommendation pipeline tables

Revision ID: 0008
Revises: 0007
Create Date: 2026-03-04 18:00:00.000000

Creates tables for the daily stock recommendation pipeline:
- stock_recommendations: Top 30 종목 추천 결과
- pipeline_run_logs: 파이프라인 실행 로그
"""

from alembic import op
import sqlalchemy as sa


revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # -- stock_recommendations --
    op.create_table(
        "stock_recommendations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        # Scoring
        sa.Column("total_score", sa.NUMERIC(8, 4), nullable=False),
        sa.Column("dart_score", sa.NUMERIC(8, 4), server_default="0"),
        sa.Column("llm_strength", sa.NUMERIC(8, 4), server_default="0"),
        sa.Column("volume_ratio", sa.NUMERIC(10, 4), server_default="0"),
        # LLM 분석 결과
        sa.Column("summary", sa.Text()),
        sa.Column("keywords", sa.JSON()),
        sa.Column("catalyst_strength", sa.Integer()),
        # 소스 참조
        sa.Column("dart_disclosure_ids", sa.JSON()),
        sa.Column("news_article_ids", sa.JSON()),
        # 종목 정보 (스냅샷)
        sa.Column("market_cap", sa.NUMERIC(20, 2)),
        sa.Column("current_price", sa.NUMERIC(12, 2)),
        sa.Column("price_change_pct", sa.NUMERIC(8, 4)),
        # 1차 필터 정보
        sa.Column("positive_prob", sa.NUMERIC(6, 4)),
        # 리스크
        sa.Column("passed_risk_filter", sa.Boolean(), server_default="true"),
        # 메타
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_stock_recommendations"),
        sa.UniqueConstraint("run_date", "rank", name="uq_recommendation_date_rank"),
    )
    op.create_index(
        "idx_recommendation_run_date",
        "stock_recommendations",
        ["run_date"],
    )
    op.create_index(
        "idx_recommendation_date_symbol",
        "stock_recommendations",
        ["run_date", "symbol"],
    )

    # -- pipeline_run_logs --
    op.create_table(
        "pipeline_run_logs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_date", sa.Date(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime()),
        sa.Column("status", sa.String(20), server_default="running"),
        # 통계
        sa.Column("total_news_collected", sa.Integer(), server_default="0"),
        sa.Column("total_dart_collected", sa.Integer(), server_default="0"),
        sa.Column("passed_sentiment_filter", sa.Integer(), server_default="0"),
        sa.Column("passed_risk_filter", sa.Integer(), server_default="0"),
        sa.Column("final_recommendations", sa.Integer(), server_default="0"),
        # LLM 사용량
        sa.Column("llm_calls", sa.Integer(), server_default="0"),
        sa.Column("llm_tokens_used", sa.Integer(), server_default="0"),
        # 에러
        sa.Column("error_message", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id", name="pk_pipeline_run_logs"),
    )
    op.create_index(
        "idx_pipeline_run_date",
        "pipeline_run_logs",
        ["run_date"],
    )


def downgrade() -> None:
    op.drop_table("pipeline_run_logs")
    op.drop_table("stock_recommendations")
