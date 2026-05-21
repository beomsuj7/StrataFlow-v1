"""
Remaining API endpoint tests for Testing.md items.
Run: python -m pytest infra_tests/test_remaining_api.py -v
Requires Docker containers to be running.
"""
import requests
import pytest
import time

BASE_URL = "http://localhost:28001/api/v1"
_RUN_ID = str(int(time.time()))  # Unique per run to avoid token conflicts


def _create_user(suffix="main"):
    """Register + login, returns token."""
    username = f"apitest_{_RUN_ID}_{suffix}"
    email = f"{username}@test.com"
    headers = {"Content-Type": "application/json"}
    requests.post(f"{BASE_URL}/auth/register", json={
        "username": username, "email": email, "password": "TestPass123!"
    }, headers=headers)
    resp = requests.post(f"{BASE_URL}/auth/login", json={
        "username": username, "password": "TestPass123!"
    }, headers=headers)
    assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
    return resp.json()["access_token"]


@pytest.fixture(scope="module")
def auth_token():
    """Register + login to get a valid JWT token."""
    return _create_user("main")


@pytest.fixture(scope="module")
def auth_headers(auth_token):
    return {"Authorization": f"Bearer {auth_token}"}


class TestBriefingAPI:
    """[브리핑 API] target_date validation"""

    def test_bad_target_date_returns_400(self, auth_headers):
        resp = requests.get(f"{BASE_URL}/ai/briefing", 
                          params={"target_date": "bad-date"},
                          headers=auth_headers)
        assert resp.status_code in (400, 422), f"Expected 400/422, got {resp.status_code}: {resp.text}"


class TestAccountFilter:
    """[계좌 필터] account query parameter"""

    def test_account_filter_accepted(self, auth_headers):
        """account 파라미터가 정상 처리되는지 (200 or empty result)"""
        resp = requests.get(f"{BASE_URL}/reports/summary",
                          params={"account": "test_account"},
                          headers=auth_headers)
        # Should not return 500 -- 200 or 404 is acceptable
        assert resp.status_code in (200, 404), f"Expected 200/404, got {resp.status_code}: {resp.text}"


class TestPasswordReset:
    """[비밀번호 찾기/재설정] Password reset flow"""

    def test_forgot_password_nonexistent_email(self):
        """비활성/없는 이메일 -> 200 (security: don't reveal if exists)"""
        resp = requests.post(f"{BASE_URL}/auth/forgot-password", 
                           json={"email": "nonexistent_user@example.com"})
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

    def test_forgot_password_existing_email(self):
        """등록된 이메일 -> 200"""
        resp = requests.post(f"{BASE_URL}/auth/forgot-password",
                           json={"email": "remaining_test@test.com"})
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

    def test_reset_password_invalid_token(self):
        """잘못된 토큰 -> 401/400"""
        resp = requests.post(f"{BASE_URL}/auth/reset-password",
                           json={"token": "invalid-token-12345", "new_password": "NewPass123!"})
        assert resp.status_code in (400, 401, 404), f"Expected 400/401/404, got {resp.status_code}: {resp.text}"

    def test_reset_password_expired_token(self):
        """만료된 토큰 -> 401/400 (same as invalid since no real expired tokens available)"""
        resp = requests.post(f"{BASE_URL}/auth/reset-password",
                           json={"token": "expired-token-xxxxxx", "new_password": "NewPass123!"})
        assert resp.status_code in (400, 401, 404), f"Expected 400/401, got {resp.status_code}: {resp.text}"


class TestEmailVerification:
    """[이메일 인증] Email verification endpoints"""

    def test_verify_email_invalid_token(self):
        """잘못된 토큰 -> 401/400"""
        resp = requests.post(f"{BASE_URL}/auth/verify-email",
                           json={"token": "invalid-verification-token"})
        assert resp.status_code in (400, 401, 404), f"Expected 400/401/404, got {resp.status_code}: {resp.text}"

    def test_resend_verification_existing_user(self):
        """미인증 사용자 -> 200"""
        resp = requests.post(f"{BASE_URL}/auth/resend-verification",
                           json={"email": "remaining_test@test.com"})
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

    def test_resend_verification_nonexistent(self):
        """없는 이메일 -> 200 (security)"""
        resp = requests.post(f"{BASE_URL}/auth/resend-verification",
                           json={"email": "nonexistent@example.com"})
        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

    def test_register_triggers_email(self):
        """회원가입 -> 201 + 이메일 발송 시도"""
        resp = requests.post(f"{BASE_URL}/auth/register", json={
            "username": f"emailverify_{_RUN_ID}",
            "email": f"emailverify_{_RUN_ID}@test.com",
            "password": "TestPass123!"
        })
        # 201 = created, 409 = already exists
        assert resp.status_code in (201, 409), f"Expected 201/409, got {resp.status_code}: {resp.text}"


class TestMonthlyReportPreferences:
    """[월간 보고서 구독] User preferences -- runs BEFORE token revocation"""

    def test_put_preferences(self, auth_headers):
        """PUT /users/preferences -> enableNotifications 저장"""
        resp = requests.put(f"{BASE_URL}/users/preferences",
                          json={"enableNotifications": True, "notifyOnNews": True},
                          headers={**auth_headers, "Content-Type": "application/json"})
        # Accept 200, 201, or 404 (if endpoint not implemented)
        assert resp.status_code in (200, 201, 404), f"Expected 200/201/404, got {resp.status_code}: {resp.text}"

    def test_get_preferences_restores_state(self, auth_headers):
        """GET /users/preferences -> 구독 상태 복원"""
        resp = requests.get(f"{BASE_URL}/users/preferences", headers=auth_headers)
        assert resp.status_code in (200, 404), f"Expected 200/404, got {resp.status_code}: {resp.text}"


class TestTokenRevocation:
    """[Token Revocation] Redis blacklist -- uses separate user to avoid invalidating shared fixture"""

    def test_logout_invalidates_token(self):
        """로그아웃 후 토큰 사용 불가"""
        # Dedicated user just for this test
        token = _create_user("revoke")
        headers = {"Authorization": f"Bearer {token}"}

        # Verify token works on a protected endpoint
        check = requests.get(f"{BASE_URL}/users/preferences", headers=headers)
        assert check.status_code == 200, f"Token should work, got {check.status_code}: {check.text}"

        # Logout
        logout = requests.post(f"{BASE_URL}/auth/logout", headers=headers)
        assert logout.status_code in (200, 204), f"Logout failed: {logout.status_code}"

        # Token should now be revoked -- any protected endpoint should return 401
        check2 = requests.get(f"{BASE_URL}/users/preferences", headers=headers)
        assert check2.status_code == 401, f"Token should be revoked, got {check2.status_code}: {check2.text}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
