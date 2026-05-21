"""
User Profile & Preferences Domain Entity Tests

UserProfile과 UserPreferences 도메인 엔티티의 불변식과 비즈니스 규칙을 검증한다.
"""
import pytest

from app.domain.entities.user_profile import (
    DEFAULT_CHART_INTERVAL,
    DEFAULT_ORDER_QUANTITY,
    DEFAULT_ORDER_TYPE,
    DEFAULT_SESSION_TIMEOUT,
    MAX_EMAIL_LENGTH,
    MAX_FULL_NAME_LENGTH,
    MAX_PHONE_LENGTH,
    VALID_CHART_INTERVALS,
    VALID_ORDER_TYPES,
    UserPreferences,
    UserProfile,
)
from shared.core.exceptions import ValidationError


# ============================================================================
# UserProfile
# ============================================================================


class TestUserProfile:
    """UserProfile 도메인 엔티티 테스트."""

    def test_create_basic(self):
        profile = UserProfile(user_id=1, username="testuser", email="test@example.com")
        assert profile.user_id == 1
        assert profile.username == "testuser"
        assert profile.email == "test@example.com"
        assert profile.full_name is None
        assert profile.phone is None
        assert profile.is_active is True

    def test_validate_success(self):
        profile = UserProfile(user_id=1, username="testuser", email="a@b.com")
        profile.validate()  # Should not raise

    def test_validate_empty_username(self):
        profile = UserProfile(user_id=1, username="", email="a@b.com")
        with pytest.raises(ValidationError, match="username"):
            profile.validate()

    def test_validate_blank_username(self):
        profile = UserProfile(user_id=1, username="   ", email="a@b.com")
        with pytest.raises(ValidationError, match="username"):
            profile.validate()

    def test_validate_email_too_long(self):
        profile = UserProfile(user_id=1, username="user", email="a" * 256)
        with pytest.raises(ValidationError, match="email"):
            profile.validate()

    def test_validate_full_name_too_long(self):
        profile = UserProfile(
            user_id=1, username="user", full_name="x" * (MAX_FULL_NAME_LENGTH + 1),
        )
        with pytest.raises(ValidationError, match="full_name"):
            profile.validate()

    def test_validate_phone_too_long(self):
        profile = UserProfile(
            user_id=1, username="user", phone="1" * (MAX_PHONE_LENGTH + 1),
        )
        with pytest.raises(ValidationError, match="phone"):
            profile.validate()


class TestUserProfileUpdate:
    """UserProfile 업데이트 메서드 테스트."""

    def test_update_email(self):
        profile = UserProfile(user_id=1, username="user", email="old@test.com")
        profile.update_email("new@test.com")
        assert profile.email == "new@test.com"

    def test_update_email_too_long(self):
        profile = UserProfile(user_id=1, username="user")
        with pytest.raises(ValidationError, match="email"):
            profile.update_email("a" * (MAX_EMAIL_LENGTH + 1))

    def test_update_full_name(self):
        profile = UserProfile(user_id=1, username="user")
        profile.update_full_name("홍길동")
        assert profile.full_name == "홍길동"

    def test_update_full_name_too_long(self):
        profile = UserProfile(user_id=1, username="user")
        with pytest.raises(ValidationError, match="full_name"):
            profile.update_full_name("x" * (MAX_FULL_NAME_LENGTH + 1))

    def test_update_phone(self):
        profile = UserProfile(user_id=1, username="user")
        profile.update_phone("010-1234-5678")
        assert profile.phone == "010-1234-5678"

    def test_update_phone_too_long(self):
        profile = UserProfile(user_id=1, username="user")
        with pytest.raises(ValidationError, match="phone"):
            profile.update_phone("1" * (MAX_PHONE_LENGTH + 1))


# ============================================================================
# UserPreferences -- Defaults
# ============================================================================


class TestUserPreferencesDefaults:
    """UserPreferences 기본값 테스트."""

    def test_defaults(self):
        prefs = UserPreferences()
        assert prefs.one_click_trading is False
        assert prefs.one_click_trading_confirmation is True
        assert prefs.default_order_quantity == DEFAULT_ORDER_QUANTITY
        assert prefs.default_order_type == DEFAULT_ORDER_TYPE
        assert prefs.enable_notifications is True
        assert prefs.session_timeout == DEFAULT_SESSION_TIMEOUT
        assert prefs.chart_default_interval == DEFAULT_CHART_INTERVAL


# ============================================================================
# UserPreferences -- Validation
# ============================================================================


class TestUserPreferencesValidation:
    """UserPreferences 검증 테스트."""

    def test_validate_success(self):
        prefs = UserPreferences()
        prefs.validate()  # Should not raise

    def test_validate_negative_order_quantity(self):
        prefs = UserPreferences(default_order_quantity=0)
        with pytest.raises(ValidationError, match="default_order_quantity"):
            prefs.validate()

    def test_validate_invalid_order_type(self):
        prefs = UserPreferences(default_order_type="INVALID")
        with pytest.raises(ValidationError, match="default_order_type"):
            prefs.validate()

    def test_validate_negative_slippage(self):
        prefs = UserPreferences(slippage_tolerance=-1.0)
        with pytest.raises(ValidationError, match="slippage_tolerance"):
            prefs.validate()

    def test_validate_stop_loss_out_of_range(self):
        prefs = UserPreferences(default_stop_loss_percent=101.0)
        with pytest.raises(ValidationError, match="stop_loss"):
            prefs.validate()

    def test_validate_take_profit_out_of_range(self):
        prefs = UserPreferences(default_take_profit_percent=-1.0)
        with pytest.raises(ValidationError, match="take_profit"):
            prefs.validate()

    def test_validate_negative_max_position(self):
        prefs = UserPreferences(max_position_size=-1.0)
        with pytest.raises(ValidationError, match="max_position_size"):
            prefs.validate()

    def test_validate_session_timeout_out_of_range(self):
        prefs = UserPreferences(session_timeout=0)
        with pytest.raises(ValidationError, match="session_timeout"):
            prefs.validate()

    def test_validate_session_timeout_too_high(self):
        prefs = UserPreferences(session_timeout=1441)
        with pytest.raises(ValidationError, match="session_timeout"):
            prefs.validate()


# ============================================================================
# UserPreferences -- Merge
# ============================================================================


class TestUserPreferencesMerge:
    """UserPreferences 부분 업데이트(merge) 테스트."""

    def test_merge_single_field(self):
        prefs = UserPreferences()
        prefs.merge({"oneClickTrading": True})
        assert prefs.one_click_trading is True

    def test_merge_multiple_fields(self):
        prefs = UserPreferences()
        prefs.merge({
            "defaultOrderQuantity": 50,
            "compactMode": True,
            "soundEnabled": False,
        })
        assert prefs.default_order_quantity == 50
        assert prefs.compact_mode is True
        assert prefs.sound_enabled is False

    def test_merge_empty_raises(self):
        prefs = UserPreferences()
        with pytest.raises(ValidationError, match="업데이트"):
            prefs.merge({})

    def test_merge_validates_after_apply(self):
        prefs = UserPreferences()
        with pytest.raises(ValidationError, match="default_order_quantity"):
            prefs.merge({"defaultOrderQuantity": 0})

    def test_merge_ignores_unknown_keys(self):
        prefs = UserPreferences()
        prefs.merge({"unknownField": "value", "soundEnabled": False})
        assert prefs.sound_enabled is False

    def test_merge_order_type_validation(self):
        prefs = UserPreferences()
        with pytest.raises(ValidationError, match="default_order_type"):
            prefs.merge({"defaultOrderType": "BAD"})


# ============================================================================
# UserPreferences -- Serialization
# ============================================================================


class TestUserPreferencesSerialization:
    """UserPreferences 직렬화/역직렬화 테스트."""

    def test_to_dict_camel_case(self):
        prefs = UserPreferences(one_click_trading=True, compact_mode=True)
        d = prefs.to_dict()
        assert d["oneClickTrading"] is True
        assert d["compactMode"] is True
        assert "one_click_trading" not in d

    def test_from_dict_camel_case(self):
        data = {
            "oneClickTrading": True,
            "defaultOrderQuantity": 200,
            "chartDefaultInterval": "1H",
        }
        prefs = UserPreferences.from_dict(data)
        assert prefs.one_click_trading is True
        assert prefs.default_order_quantity == 200
        assert prefs.chart_default_interval == "1H"

    def test_from_dict_empty(self):
        prefs = UserPreferences.from_dict({})
        assert prefs.default_order_quantity == DEFAULT_ORDER_QUANTITY
        assert prefs.one_click_trading is False

    def test_roundtrip(self):
        original = UserPreferences(
            one_click_trading=True,
            default_order_quantity=50,
            sound_enabled=False,
        )
        d = original.to_dict()
        restored = UserPreferences.from_dict(d)
        assert restored.one_click_trading == original.one_click_trading
        assert restored.default_order_quantity == original.default_order_quantity
        assert restored.sound_enabled == original.sound_enabled

    def test_from_dict_partial_data(self):
        """일부 필드만 있는 JSON에서도 나머지는 기본값."""
        data = {"soundEnabled": False}
        prefs = UserPreferences.from_dict(data)
        assert prefs.sound_enabled is False
        assert prefs.one_click_trading is False  # default
        assert prefs.default_order_quantity == DEFAULT_ORDER_QUANTITY
