"""DB sync fixes

Add unique constraints to prevent duplicate records in news_sentiment
and stock_financials tables. Deduplicate existing rows before applying.

Revision ID: 0004
Revises: 0003
Create Date: 2026-05-14 10:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- 1. news_sentiment: add unique constraint (symbol, article_id) ---
    # First, remove duplicates keeping only the latest entry per (symbol, article_id)
    op.execute("""
        DELETE FROM news_sentiment
        WHERE id NOT IN (
            SELECT MAX(id)
            FROM news_sentiment
            WHERE article_id IS NOT NULL
            GROUP BY symbol, article_id
        )
        AND article_id IS NOT NULL
    """)
    op.create_unique_constraint(
        "uq_news_sentiment_symbol_article",
        "news_sentiment",
        ["symbol", "article_id"],
    )

    # --- 2. stock_financials: add unique constraint (symbol, fiscal_year, fiscal_quarter, report_type) ---
    # Remove duplicates keeping only the latest entry
    op.execute("""
        DELETE FROM stock_financials
        WHERE id NOT IN (
            SELECT MAX(id)
            FROM stock_financials
            GROUP BY symbol, fiscal_year, fiscal_quarter, report_type
        )
    """)
    op.create_unique_constraint(
        "uq_stock_financials_period",
        "stock_financials",
        ["symbol", "fiscal_year", "fiscal_quarter", "report_type"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_stock_financials_period", "stock_financials", type_="unique")
    op.drop_constraint("uq_news_sentiment_symbol_article", "news_sentiment", type_="unique")
