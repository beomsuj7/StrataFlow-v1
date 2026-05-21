"""news_articles_and_symbols (squashed)

Create news_articles and news_symbols tables with performance indexes.
Squashed: includes sentiment probability columns from 0013.

Revision ID: 0003
Revises: 0002
Create Date: 2026-02-20 12:00:00

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # -- news_articles ----------------------------------------------------
    op.create_table(
        "news_articles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("source", sa.String(100), nullable=True),
        sa.Column("category", sa.String(50), nullable=True),
        sa.Column("author", sa.String(200), nullable=True),
        sa.Column("symbol", sa.String(20), nullable=True),
        sa.Column("language", sa.String(5), server_default="ko", nullable=True),
        sa.Column("sentiment_score", sa.Numeric(5, 4), nullable=True),
        sa.Column("positive_prob", sa.Numeric(6, 4), nullable=True),
        sa.Column("negative_prob", sa.Numeric(6, 4), nullable=True),
        sa.Column("neutral_prob", sa.Numeric(6, 4), nullable=True),
        sa.Column("published_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    # Individual column indexes
    op.create_index("idx_news_published_at", "news_articles", [sa.text("published_at DESC")])
    op.create_index("idx_news_category", "news_articles", ["category"])
    op.create_index("idx_news_symbol", "news_articles", ["symbol"])
    op.create_index(op.f("ix_news_articles_id"), "news_articles", ["id"])

    # Unique URL for deduplication
    op.create_index("idx_news_url", "news_articles", ["url"], unique=True)

    # Composite: category + time
    op.create_index("idx_news_category_time", "news_articles", ["category", sa.text("published_at DESC")])

    # Sentiment probability index
    op.create_index("idx_news_positive_prob", "news_articles", ["positive_prob"])

    # Full-text search (GIN index)
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_news_fulltext "
        "ON news_articles USING gin("
        "to_tsvector('english', title || ' ' || COALESCE(summary, '') || ' ' || COALESCE(content, ''))"
        ")"
    )

    # -- news_symbols -----------------------------------------------------
    op.create_table(
        "news_symbols",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("news_id", sa.Integer(), sa.ForeignKey("news_articles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("symbol", sa.String(20), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_news_symbols_news_id", "news_symbols", ["news_id"])
    op.create_index("idx_news_symbols_symbol", "news_symbols", ["symbol"])
    op.create_index("idx_news_symbols_symbol_time", "news_symbols", ["symbol", "news_id"])
    op.create_index(op.f("ix_news_symbols_id"), "news_symbols", ["id"])

    # -- Materialized Views -----------------------------------------------
    op.execute("""
        CREATE MATERIALIZED VIEW IF NOT EXISTS trending_topics_24h AS
        SELECT
            category,
            COUNT(*) as count,
            MAX(published_at) as last_article_at
        FROM news_articles
        WHERE published_at >= NOW() - INTERVAL '24 hours'
        GROUP BY category
        ORDER BY count DESC
    """)
    op.execute("CREATE INDEX IF NOT EXISTS idx_trending_topics_count ON trending_topics_24h(count DESC)")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_trending_topics_unique ON trending_topics_24h(category)")

    op.execute("""
        CREATE MATERIALIZED VIEW IF NOT EXISTS symbol_news_count_72h AS
        SELECT
            ns.symbol,
            COUNT(DISTINCT n.id) as article_count,
            MAX(n.published_at) as latest_article_at
        FROM news_symbols ns
        JOIN news_articles n ON ns.news_id = n.id
        WHERE n.published_at >= NOW() - INTERVAL '72 hours'
        GROUP BY ns.symbol
        ORDER BY article_count DESC
    """)
    op.execute("CREATE INDEX IF NOT EXISTS idx_symbol_news_count ON symbol_news_count_72h(article_count DESC)")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_symbol_news_count_unique ON symbol_news_count_72h(symbol)")

    # -- Refresh function -------------------------------------------------
    op.execute("""
        CREATE OR REPLACE FUNCTION refresh_news_materialized_views()
        RETURNS void AS $$
        BEGIN
            REFRESH MATERIALIZED VIEW CONCURRENTLY trending_topics_24h;
            REFRESH MATERIALIZED VIEW CONCURRENTLY symbol_news_count_72h;
        END;
        $$ LANGUAGE plpgsql
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS refresh_news_materialized_views()")
    op.execute("DROP MATERIALIZED VIEW IF EXISTS symbol_news_count_72h CASCADE")
    op.execute("DROP MATERIALIZED VIEW IF EXISTS trending_topics_24h CASCADE")
    op.drop_table("news_symbols")
    op.drop_table("news_articles")
