"""Widen news_articles.url from varchar(500) to varchar(2048)

Revision ID: 0011
Revises: 0010
Create Date: 2026-03-10 13:00:00.000000

Fixes: "value too long for type character varying(500)" errors when
inserting news articles with URLs longer than 500 characters.
"""
from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "news_articles",
        "url",
        type_=sa.String(2048),
        existing_type=sa.String(500),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "news_articles",
        "url",
        type_=sa.String(500),
        existing_type=sa.String(2048),
        existing_nullable=False,
    )
