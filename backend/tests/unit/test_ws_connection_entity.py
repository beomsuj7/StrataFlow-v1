"""
Unit tests for ``backend.app.domain.entities.ws_connection``

Tests constants, frozen VOs, and pure functions.
"""
from __future__ import annotations

from dataclasses import FrozenInstanceError
from decimal import Decimal

import pytest

from app.domain.entities.ws_connection import (
    ANONYMOUS_USERNAME,
    VALID_CLIENT_MESSAGE_TYPES,
    WS_CLOSE_NORMAL,
    WS_CLOSE_POLICY_VIOLATION,
    TokenValidationResult,
    ClassifiedMessage,
    PriceUpdatePayload,
    ConnectionStatus,
    validate_token,
    classify_client_message,
    transform_redis_market_data,
    build_price_update_envelope,
    build_connection_status,
    make_client_id,
)


# ------------------------------------------------------------------
# Constants
# ------------------------------------------------------------------
class TestConstants:
    def test_anonymous_username(self):
        assert ANONYMOUS_USERNAME == "anonymous"

    def test_valid_message_types(self):
        assert VALID_CLIENT_MESSAGE_TYPES == {"ping", "subscribe", "unsubscribe", "broadcast"}

    def test_close_normal(self):
        assert WS_CLOSE_NORMAL == 1000

    def test_close_policy_violation(self):
        assert WS_CLOSE_POLICY_VIOLATION == 1008


# ------------------------------------------------------------------
# VO Immutability
# ------------------------------------------------------------------
class TestVOImmutability:
    def test_token_validation_result_frozen(self):
        r = TokenValidationResult(username="test", is_valid=True)
        with pytest.raises(AttributeError):
            r.username = "hack"

    def test_classified_message_frozen(self):
        m = ClassifiedMessage(msg_type="ping", is_known=True)
        with pytest.raises(AttributeError):
            m.msg_type = "subscribe"

    def test_price_update_payload_frozen(self):
        p = PriceUpdatePayload(symbol="005930", current_price=Decimal("75000"))
        with pytest.raises(AttributeError):
            p.current_price = Decimal("0")

    def test_connection_status_frozen(self):
        s = ConnectionStatus(total_connections=5)
        with pytest.raises(AttributeError):
            s.total_connections = 0


# ------------------------------------------------------------------
# validate_token
# ------------------------------------------------------------------
class _FakeTokenData:
    def __init__(self, username: str = "testuser"):
        self.username = username


class TestValidateToken:
    def test_no_token_anonymous_allowed(self):
        result = validate_token(None, allow_anonymous=True)
        assert result.is_valid
        assert result.username == ANONYMOUS_USERNAME
        assert not result.should_reject

    def test_no_token_anonymous_disallowed(self):
        result = validate_token(None, allow_anonymous=False)
        assert not result.is_valid
        assert result.should_reject
        assert result.error_message == "Authentication required"

    def test_valid_token(self):
        def good_decode(token, token_type):
            return _FakeTokenData(username="alice")
        result = validate_token("good_jwt", decode_fn=good_decode)
        assert result.is_valid
        assert result.username == "alice"
        assert not result.should_reject

    def test_expired_token(self):
        def expired_decode(token, token_type):
            raise ValueError("Token has expired")
        result = validate_token("old_jwt", decode_fn=expired_decode)
        assert result.should_reject
        assert "expired" in result.error_message.lower()

    def test_invalid_token(self):
        def bad_decode(token, token_type):
            raise ValueError("Invalid signature")
        result = validate_token("bad_jwt", decode_fn=bad_decode)
        assert result.should_reject
        assert "invalid" in result.error_message.lower()

    def test_unknown_error(self):
        def crash_decode(token, token_type):
            raise RuntimeError("Something unexpected")
        result = validate_token("crash_jwt", decode_fn=crash_decode)
        assert result.should_reject
        assert result.error_message == "Authentication failed"

    def test_token_present_no_decoder(self):
        result = validate_token("some_jwt", decode_fn=None)
        assert result.should_reject
        assert "not configured" in result.error_message

    def test_empty_string_token_treated_as_none(self):
        result = validate_token("", allow_anonymous=True)
        assert result.is_valid
        assert result.username == ANONYMOUS_USERNAME

    def test_could_not_validate_error(self):
        def decode_fn(token, token_type):
            raise ValueError("Could not validate credentials")
        result = validate_token("jwt", decode_fn=decode_fn)
        assert result.should_reject
        assert "invalid" in result.error_message.lower()


# ------------------------------------------------------------------
# classify_client_message
# ------------------------------------------------------------------
class TestClassifyClientMessage:
    def test_ping(self):
        result = classify_client_message({"type": "ping", "timestamp": "t1"})
        assert result.msg_type == "ping"
        assert result.is_known
        assert result.timestamp == "t1"

    def test_subscribe(self):
        result = classify_client_message({"type": "subscribe", "symbols": ["005930", "000660"]})
        assert result.msg_type == "subscribe"
        assert result.is_known
        assert result.symbols == ["005930", "000660"]

    def test_unsubscribe(self):
        result = classify_client_message({"type": "unsubscribe", "symbols": ["005930"]})
        assert result.msg_type == "unsubscribe"
        assert result.is_known

    def test_broadcast(self):
        result = classify_client_message({"type": "broadcast"})
        assert result.msg_type == "broadcast"
        assert result.is_known

    def test_unknown_type(self):
        result = classify_client_message({"type": "custom_stuff"})
        assert result.msg_type == "custom_stuff"
        assert not result.is_known

    def test_no_type(self):
        result = classify_client_message({"data": "hello"})
        assert result.msg_type is None
        assert not result.is_known

    def test_empty_dict(self):
        result = classify_client_message({})
        assert result.msg_type is None
        assert result.symbols == []

    def test_raw_preserved(self):
        raw = {"type": "ping", "extra": "data"}
        result = classify_client_message(raw)
        assert result.raw == raw


# ------------------------------------------------------------------
# transform_redis_market_data
# ------------------------------------------------------------------
class TestTransformRedisMarketData:
    def test_full_message(self):
        msg = {
            "symbol": "005930",
            "price": 75000,
            "change": 1500,
            "changePercent": 2.04,
            "volume": 12345678,
            "timestamp": "2026-02-22T10:00:00Z",
        }
        payload = transform_redis_market_data(msg)
        assert payload.symbol == "005930"
        assert payload.current_price == Decimal("75000")
        assert payload.change_amount == Decimal("1500")
        assert payload.change_percent == 2.04
        assert payload.volume == 12345678
        assert payload.timestamp == "2026-02-22T10:00:00Z"

    def test_missing_fields_default_to_zero(self):
        payload = transform_redis_market_data({})
        assert payload.symbol == ""
        assert payload.current_price == Decimal("0")
        assert payload.volume == 0
        assert payload.timestamp is None

    def test_string_numeric_values(self):
        msg = {"symbol": "A", "price": "100.5", "change": "2.5", "changePercent": "1.1", "volume": "500"}
        payload = transform_redis_market_data(msg)
        assert payload.current_price == Decimal("100.5")
        assert payload.volume == 500


# ------------------------------------------------------------------
# build_price_update_envelope
# ------------------------------------------------------------------
class TestBuildPriceUpdateEnvelope:
    def test_envelope_structure(self):
        payload = PriceUpdatePayload(
            symbol="005930", current_price=Decimal("75000"), change_amount=Decimal("1500"),
            change_percent=2.04, volume=12345678, timestamp="t"
        )
        envelope = build_price_update_envelope(payload)
        assert envelope["type"] == "price_update"
        assert envelope["symbol"] == "005930"
        assert envelope["data"]["current_price"] == 75000.0
        assert envelope["data"]["volume"] == 12345678
        assert envelope["timestamp"] == "t"


# ------------------------------------------------------------------
# build_connection_status
# ------------------------------------------------------------------
class TestBuildConnectionStatus:
    def test_basic(self):
        status = build_connection_status(
            total=15,
            room_counts={"market_data": 10, "orders": 5},
            subscription_count=8,
        )
        assert status.total_connections == 15
        assert status.rooms == {"market_data": 10, "orders": 5}
        assert status.active_subscriptions == 8

    def test_empty(self):
        status = build_connection_status(total=0, room_counts={}, subscription_count=0)
        assert status.total_connections == 0
        assert status.rooms == {}

    def test_rooms_is_copy(self):
        original = {"a": 1}
        status = build_connection_status(total=1, room_counts=original, subscription_count=0)
        original["b"] = 2
        assert "b" not in status.rooms


# ------------------------------------------------------------------
# make_client_id
# ------------------------------------------------------------------
class TestMakeClientId:
    def test_format(self):
        assert make_client_id("alice", 12345) == "alice_12345"

    def test_anonymous(self):
        assert make_client_id(ANONYMOUS_USERNAME, 99) == "anonymous_99"
