"""
Secret Loading Utilities (DEPRECATED)
======================================

이 모듈은 하위 호환을 위해 유지되지만, 실제 비밀 로딩은
Pydantic BaseSettings가 ``.env`` / ``.env.example`` 에서 자동 처리합니다.

환경별 동작:
    - **Production**: 루트 ``.env`` 파일 사용
    - **Development**: ``.env`` 없으면 ``.env.example`` 자동 fallback

Docker Secrets, infra/secrets 등 별도 비밀 파일 시스템은 사용하지 않습니다.
"""
import logging
from typing import Optional

logger = logging.getLogger(__name__)


def _load_secret(secret_name: str) -> Optional[str]:
    """
    (DEPRECATED) 하위 호환용 stub -- 항상 None을 반환합니다.

    모든 비밀 값은 Pydantic BaseSettings가 ``.env`` / ``.env.example`` 에서
    자동으로 로드합니다. 이 함수를 직접 호출할 필요가 없습니다.

    Args:
        secret_name: Name of the secret (e.g., ``"kis_app_key"``).

    Returns:
        Always *None*.
    """
    return None
