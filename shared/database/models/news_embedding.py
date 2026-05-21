"""
News Embedding Model

pgvector 기반 뉴스 임베딩 테이블.
RAG (Retrieval-Augmented Generation) 용도로 사용.
벡터 검색은 raw SQL(cosine similarity)로 수행하되,
메타데이터 CRUD 는 이 ORM 모델을 통해 처리할 수 있다.

NOTE: ``embedding`` 컬럼은 pgvector의 ``vector(1536)`` 타입이므로
      pgvector Python 패키지 없이는 ORM에서 직접 읽기/쓰기가 어렵다.
      벡터 연산이 필요한 경우 ``sqlalchemy.text()`` 로 raw SQL 을 사용한다.
"""
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Text,
    func,
)
from shared.core.timezone import KST
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from .base import Base


def _now_kst() -> datetime:
    return datetime.now(KST)


class NewsEmbeddingModel(Base):
    """
    News embedding for vector similarity search.

    Table created by ``infra/postgres/init-extensions.sql``.
    Populated by ``crawler/app/collectors/news_vectorizer.py``.
    """
    __tablename__ = "news_embeddings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    uuid = Column(PG_UUID(as_uuid=True), unique=True, nullable=False, server_default=func.uuid_generate_v4())

    # News article reference
    news_id = Column(Integer, nullable=True)
    symbol = Column(String(20), nullable=True, index=True)

    # embedding column is vector(1536) -- managed via raw SQL
    # embedding = Column(...)  # requires pgvector Python package

    # Metadata
    title = Column(Text, nullable=True)
    summary = Column(Text, nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True, index=True)

    created_at = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now())
    updated_at = Column(DateTime(timezone=True), default=_now_kst, server_default=func.now())

    # Tell Alembic not to auto-generate migrations for this table
    # (managed by init-extensions.sql, not alembic)
    __table_args__ = {"extend_existing": True}
