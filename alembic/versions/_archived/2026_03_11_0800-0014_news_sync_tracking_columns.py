"""Add es_synced_at and sentiment_updated_at to news_articles

Revision ID: 0014
Revises: 0013
Create Date: 2026-03-11 08:00:00

Tracks which articles have already been exported to Elasticsearch so that
the sync job only sends new/changed rows instead of re-exporting everything.
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers
revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "news_articles",
        sa.Column("es_synced_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "news_articles",
        sa.Column("sentiment_updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "idx_news_es_synced_at",
        "news_articles",
        ["es_synced_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_news_es_synced_at", table_name="news_articles")
    op.drop_column("news_articles", "sentiment_updated_at")
    op.drop_column("news_articles", "es_synced_at")
