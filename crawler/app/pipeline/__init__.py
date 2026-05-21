"""
Recommendation Pipeline Package

주식 추천 파이프라인:
  - recommendation_pipeline: 메인 5단계 파이프라인 오케스트레이터
"""

from crawler.app.pipeline.recommendation_pipeline import (
    RecommendationPipeline,
    run_recommendation_pipeline,
)

__all__ = [
    "RecommendationPipeline",
    "run_recommendation_pipeline",
]
