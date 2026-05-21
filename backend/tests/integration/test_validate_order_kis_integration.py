"""
Test Order Validation with KIS API Integration
validate_order endpoint가 실제 KIS API를 호출하는지 테스트
"""
import pytest
from decimal import Decimal
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession

pytestmark = pytest.mark.skipif(
    True,
    reason="KIS API integration tests require live KIS API credentials and test_token fixture"
)

from app.main import app
from shared.core.config import settings


@pytest.mark.asyncio
async def test_validate_order_kis_integration(
    async_client: AsyncClient,
    test_token: str
):
    """
    Test POST /orders/validate with real KIS API integration
    
    실제 KIS API에서 계좌 정보를 가져와서 검증하는지 확인
    """
    # Arrange
    request_data = {
        "symbol": "005930",  # Samsung Electronics
        "side": "BUY",
        "quantity": 1,
        "price": 70000,
        "order_type": "LIMIT"
    }
    
    headers = {
        "Authorization": f"Bearer {test_token}",
        "Content-Type": "application/json"
    }
    
    # Act
    response = await async_client.post(
        "/api/v1/trading/orders/validate",
        json=request_data,
        headers=headers
    )
    
    # Assert
    assert response.status_code == 200
    data = response.json()
    
    # Validation 결과 확인
    assert "validation" in data
    assert "valid" in data["validation"]
    
    # KIS에서 가져온 실제 잔고 정보 확인
    assert "available_cash" in data
    assert data["available_cash"] is not None
    assert isinstance(data["available_cash"], (int, float, str))
    
    # 예상 비용 계산 확인
    assert "estimated_cost" in data
    assert "estimated_fee" in data
    assert "total_cost" in data
    
    print(f"[OK] Validation Result: {data['validation']}")
    print(f"[OK] Available Cash: {data['available_cash']}")
    print(f"[OK] Total Cost: {data['total_cost']}")


@pytest.mark.asyncio
async def test_validate_order_with_kis_position_check(
    async_client: AsyncClient,
    test_token: str
):
    """
    Test order validation with KIS position checking
    
    KIS API에서 현재 보유 종목을 확인하여 매도 가능 여부 검증
    """
    # Arrange - SELL 주문으로 테스트
    request_data = {
        "symbol": "005930",
        "side": "SELL",
        "quantity": 1,
        "price": 70000,
        "order_type": "LIMIT"
    }
    
    headers = {
        "Authorization": f"Bearer {test_token}",
        "Content-Type": "application/json"
    }
    
    # Act
    response = await async_client.post(
        "/api/v1/trading/orders/validate",
        json=request_data,
        headers=headers
    )
    
    # Assert
    assert response.status_code == 200
    data = response.json()
    
    # 매도 가능 수량 확인
    validation = data["validation"]
    
    # 보유 주식이 없으면 에러, 있으면 valid
    if not validation["valid"]:
        assert "errors" in validation
        assert len(validation["errors"]) > 0
        print(f"[OK] Correctly detected insufficient shares: {validation['errors']}")
    else:
        print(f"[OK] Valid sell order (user has shares)")
    

@pytest.mark.asyncio
async def test_validate_order_kis_market_price(
    async_client: AsyncClient,
    test_token: str
):
    """
    Test market price fetching from KIS API
    
    KIS에서 현재가를 가져와서 검증에 활용하는지 확인
    """
    # Arrange - 가격 없이 MARKET 주문
    request_data = {
        "symbol": "005930",
        "side": "BUY",
        "quantity": 1,
        "order_type": "MARKET"
    }
    
    headers = {
        "Authorization": f"Bearer {test_token}",
        "Content-Type": "application/json"
    }
    
    # Act
    response = await async_client.post(
        "/api/v1/trading/orders/validate",
        json=request_data,
        headers=headers
    )
    
    # Assert
    assert response.status_code == 200
    data = response.json()
    
    # KIS에서 가져온 현재가 확인
    assert "current_market_price" in data
    current_price = data["current_market_price"]
    
    if current_price:
        assert Decimal(str(current_price)) > 0
        print(f"[OK] Fetched current market price from KIS: {current_price}")
    else:
        print("[WARN] Market price not available")


@pytest.mark.asyncio
async def test_validate_order_kis_error_handling(
    async_client: AsyncClient,
    test_token: str
):
    """
    Test error handling when KIS API fails
    
    KIS API 호출 실패 시 적절한 에러 처리 확인
    """
    # Arrange - 잘못된 종목코드로 KIS API 에러 유도
    request_data = {
        "symbol": "000000",  # Invalid symbol
        "side": "BUY",
        "quantity": 1,
        "price": 1000,
        "order_type": "LIMIT"
    }
    
    headers = {
        "Authorization": f"Bearer {test_token}",
        "Content-Type": "application/json"
    }
    
    # Act
    response = await async_client.post(
        "/api/v1/trading/orders/validate",
        json=request_data,
        headers=headers
    )
    
    # Assert
    # KIS API 에러 시 503 또는 validation error
    if response.status_code == 503:
        assert "detail" in response.json()
        print(f"[OK] Correctly handled KIS API error with 503")
    else:
        # 또는 validation에서 에러 처리
        assert response.status_code in [200, 400]
        print(f"[OK] Handled invalid symbol gracefully")


# Conftest fixtures that need to be defined in conftest.py
"""
Required fixtures in conftest.py:

@pytest.fixture
async def test_token() -> str:
    # Generate a valid JWT token with TRADE scope
    from app.infrastructure.security import create_access_token
    token = create_access_token(
        data={"sub": "testuser", "scopes": ["TRADE"]},
        expires_delta=timedelta(minutes=30)
    )
    return token

@pytest.fixture
async def async_client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
"""
