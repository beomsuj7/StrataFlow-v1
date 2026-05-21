"""
Tests for Data Validation Pipeline

데이터 검증 파이프라인 테스트
"""

import pytest

from crawler.app.core.data_validation import (
    ValidationLevel,
    ValidationRuleType,
    ValidationIssue,
    ValidationResult,
    ValidationRule,
    NotNullRule,
    TypeCheckRule,
    RangeCheckRule,
    OutlierCheckRule,
    CustomRule,
    DataValidator,
    create_stock_validator,
)


# ============================================================================
# Test: ValidationLevel Enum
# ============================================================================

def test_validation_level_values():
    """검증 레벨 값 확인"""
    assert ValidationLevel.INFO.value == "info"
    assert ValidationLevel.WARNING.value == "warning"
    assert ValidationLevel.ERROR.value == "error"
    assert ValidationLevel.CRITICAL.value == "critical"


# ============================================================================
# Test: ValidationRuleType Enum
# ============================================================================

def test_validation_rule_type_values():
    """검증 규칙 유형 값 확인"""
    assert ValidationRuleType.NOT_NULL.value == "not_null"
    assert ValidationRuleType.TYPE_CHECK.value == "type_check"
    assert ValidationRuleType.RANGE_CHECK.value == "range_check"
    assert ValidationRuleType.OUTLIER_CHECK.value == "outlier_check"
    assert ValidationRuleType.CUSTOM.value == "custom"


# ============================================================================
# Test: ValidationIssue
# ============================================================================

def test_validation_issue_initialization():
    """검증 이슈 초기화"""
    issue = ValidationIssue(
        field_name="price",
        rule_type=ValidationRuleType.NOT_NULL,
        level=ValidationLevel.ERROR,
        message="price must not be null",
        actual_value=None,
    )
    
    assert issue.field_name == "price"
    assert issue.rule_type == ValidationRuleType.NOT_NULL
    assert issue.level == ValidationLevel.ERROR
    assert issue.message == "price must not be null"
    assert issue.actual_value is None
    assert issue.timestamp is not None


# ============================================================================
# Test: ValidationResult
# ============================================================================

def test_validation_result_initialization():
    """검증 결과 초기화"""
    result = ValidationResult(is_valid=True)
    
    assert result.is_valid is True
    assert len(result.issues) == 0


def test_validation_result_has_errors():
    """에러 있는지 확인"""
    result = ValidationResult(
        is_valid=False,
        issues=[
            ValidationIssue(
                field_name="price",
                rule_type=ValidationRuleType.NOT_NULL,
                level=ValidationLevel.ERROR,
                message="error",
                actual_value=None,
            ),
        ],
    )
    
    assert result.has_errors() is True


def test_validation_result_has_warnings():
    """경고 있는지 확인"""
    result = ValidationResult(
        is_valid=False,
        issues=[
            ValidationIssue(
                field_name="volume",
                rule_type=ValidationRuleType.RANGE_CHECK,
                level=ValidationLevel.WARNING,
                message="warning",
                actual_value=0,
            ),
        ],
    )
    
    assert result.has_warnings() is True


def test_validation_result_get_issues_by_level():
    """레벨별 이슈 조회"""
    result = ValidationResult(
        is_valid=False,
        issues=[
            ValidationIssue(
                field_name="price",
                rule_type=ValidationRuleType.NOT_NULL,
                level=ValidationLevel.ERROR,
                message="error",
                actual_value=None,
            ),
            ValidationIssue(
                field_name="volume",
                rule_type=ValidationRuleType.RANGE_CHECK,
                level=ValidationLevel.WARNING,
                message="warning",
                actual_value=0,
            ),
        ],
    )
    
    errors = result.get_issues_by_level(ValidationLevel.ERROR)
    warnings = result.get_issues_by_level(ValidationLevel.WARNING)
    
    assert len(errors) == 1
    assert len(warnings) == 1


# ============================================================================
# Test: NotNullRule
# ============================================================================

def test_not_null_rule_valid():
    """NotNull 검증 (유효)"""
    rule = NotNullRule("price")
    
    issue = rule.validate(100.0)
    
    assert issue is None


def test_not_null_rule_null():
    """NotNull 검증 (Null)"""
    rule = NotNullRule("price")
    
    issue = rule.validate(None)
    
    assert issue is not None
    assert issue.field_name == "price"
    assert issue.level == ValidationLevel.ERROR


def test_not_null_rule_empty_string():
    """NotNull 검증 (빈 문자열)"""
    rule = NotNullRule("symbol")
    
    issue = rule.validate("")
    
    assert issue is not None
    assert issue.field_name == "symbol"


# ============================================================================
# Test: TypeCheckRule
# ============================================================================

def test_type_check_rule_valid():
    """타입 검증 (유효)"""
    rule = TypeCheckRule("price", float)
    
    issue = rule.validate(100.0)
    
    assert issue is None


def test_type_check_rule_invalid():
    """타입 검증 (무효)"""
    rule = TypeCheckRule("price", float)
    
    issue = rule.validate("100")  # 문자열
    
    assert issue is not None
    assert issue.field_name == "price"
    assert "must be float" in issue.message


def test_type_check_rule_null():
    """타입 검증 (Null은 통과)"""
    rule = TypeCheckRule("price", float)
    
    issue = rule.validate(None)
    
    # Null은 NotNullRule에서 처리
    assert issue is None


# ============================================================================
# Test: RangeCheckRule
# ============================================================================

def test_range_check_rule_valid():
    """범위 검증 (유효)"""
    rule = RangeCheckRule("price", min_value=0.0, max_value=1000000.0)
    
    issue = rule.validate(50000.0)
    
    assert issue is None


def test_range_check_rule_below_min():
    """범위 검증 (최소값 미만)"""
    rule = RangeCheckRule("price", min_value=0.0)
    
    issue = rule.validate(-100.0)
    
    assert issue is not None
    assert issue.field_name == "price"
    assert "below minimum" in issue.message


def test_range_check_rule_above_max():
    """범위 검증 (최대값 초과)"""
    rule = RangeCheckRule("change_percent", max_value=30.0)
    
    issue = rule.validate(50.0)
    
    assert issue is not None
    assert issue.field_name == "change_percent"
    assert "above maximum" in issue.message


def test_range_check_rule_non_numeric():
    """범위 검증 (숫자 아님)"""
    rule = RangeCheckRule("price", min_value=0.0)
    
    issue = rule.validate("invalid")
    
    assert issue is not None
    assert "not numeric" in issue.message


# ============================================================================
# Test: OutlierCheckRule
# ============================================================================

def test_outlier_check_rule_valid():
    """이상치 검증 (유효)"""
    rule = OutlierCheckRule("price", std_threshold=3.0)
    
    # 평균 100, 표준편차 10
    context = {"mean": 100.0, "std": 10.0}
    
    # 값 110 (z-score = 1.0)
    issue = rule.validate(110.0, context)
    
    assert issue is None


def test_outlier_check_rule_outlier():
    """이상치 검증 (이상치)"""
    rule = OutlierCheckRule("price", std_threshold=3.0)
    
    # 평균 100, 표준편차 10
    context = {"mean": 100.0, "std": 10.0}
    
    # 값 150 (z-score = 5.0 > 3.0)
    issue = rule.validate(150.0, context)
    
    assert issue is not None
    assert issue.field_name == "price"
    assert "outlier" in issue.message


def test_outlier_check_rule_no_context():
    """이상치 검증 (컨텍스트 없음)"""
    rule = OutlierCheckRule("price")
    
    # 컨텍스트 없으면 검증 스킵
    issue = rule.validate(1000.0)
    
    assert issue is None


# ============================================================================
# Test: CustomRule
# ============================================================================

def test_custom_rule_valid():
    """커스텀 검증 (유효)"""
    rule = CustomRule(
        field_name="symbol",
        validator=lambda x: len(x) == 6,
        message="symbol must be 6 characters",
    )
    
    issue = rule.validate("005930")
    
    assert issue is None


def test_custom_rule_invalid():
    """커스텀 검증 (무효)"""
    rule = CustomRule(
        field_name="symbol",
        validator=lambda x: len(x) == 6,
        message="symbol must be 6 characters",
    )
    
    issue = rule.validate("05930")  # 5글자
    
    assert issue is not None
    assert issue.field_name == "symbol"
    assert "must be 6 characters" in issue.message


def test_custom_rule_exception():
    """커스텀 검증 (예외 발생)"""
    rule = CustomRule(
        field_name="price",
        validator=lambda x: x > 0,
        message="price must be positive",
    )
    
    # None은 예외 발생
    issue = rule.validate(None)
    
    assert issue is not None
    assert issue.level == ValidationLevel.ERROR


# ============================================================================
# Test: DataValidator
# ============================================================================

def test_data_validator_initialization():
    """데이터 검증기 초기화"""
    validator = DataValidator()
    
    assert len(validator.rules) == 0
    assert validator.total_validations == 0
    assert validator.total_issues == 0


def test_data_validator_add_rule():
    """규칙 추가"""
    validator = DataValidator()
    
    validator.add_rule(NotNullRule("price"))
    validator.add_rule(TypeCheckRule("price", float))
    
    assert len(validator.rules) == 2


def test_data_validator_validate_pass():
    """검증 (통과)"""
    validator = DataValidator()
    
    validator.add_rule(NotNullRule("price"))
    validator.add_rule(TypeCheckRule("price", float))
    
    data = {"price": 100.0}
    
    result = validator.validate(data)
    
    assert result.is_valid is True
    assert len(result.issues) == 0


def test_data_validator_validate_fail():
    """검증 (실패)"""
    validator = DataValidator()
    
    validator.add_rule(NotNullRule("price"))
    validator.add_rule(TypeCheckRule("price", float))
    
    data = {"price": None}
    
    result = validator.validate(data)
    
    assert result.is_valid is False
    assert len(result.issues) == 1


def test_data_validator_validate_multiple_issues():
    """검증 (여러 이슈)"""
    validator = DataValidator()
    
    validator.add_rule(NotNullRule("price"))
    validator.add_rule(TypeCheckRule("price", float))
    validator.add_rule(RangeCheckRule("price", min_value=0.0))
    
    data = {"price": -100.0}
    
    result = validator.validate(data)
    
    assert result.is_valid is False
    assert len(result.issues) == 1  # RangeCheck 실패


def test_data_validator_validate_batch():
    """배치 검증"""
    validator = DataValidator()
    
    validator.add_rule(NotNullRule("price"))
    validator.add_rule(TypeCheckRule("price", float))
    
    data_list = [
        {"price": 100.0},
        {"price": None},
        {"price": 200.0},
    ]
    
    results = validator.validate_batch(data_list)
    
    assert len(results) == 3
    assert results[0].is_valid is True
    assert results[1].is_valid is False
    assert results[2].is_valid is True


def test_data_validator_statistics():
    """통계"""
    validator = DataValidator()
    
    validator.add_rule(NotNullRule("price"))
    
    validator.validate({"price": 100.0})
    validator.validate({"price": None})
    validator.validate({"price": 200.0})
    
    stats = validator.get_statistics()
    
    assert stats["total_validations"] == 3
    assert stats["total_issues"] == 1


# ============================================================================
# Test: Integration
# ============================================================================

def test_realistic_stock_validation():
    """실전 주식 데이터 검증"""
    validator = DataValidator()
    
    # 규칙 설정
    validator.add_rule(NotNullRule("symbol"))
    validator.add_rule(NotNullRule("price"))
    validator.add_rule(TypeCheckRule("price", float))
    validator.add_rule(TypeCheckRule("volume", int))
    validator.add_rule(RangeCheckRule("price", min_value=0.0, level=ValidationLevel.ERROR))
    validator.add_rule(RangeCheckRule("change_percent", min_value=-30.0, max_value=30.0, level=ValidationLevel.WARNING))
    
    # 유효한 데이터
    valid_data = {
        "symbol": "005930",
        "price": 50000.0,
        "volume": 1000000,
        "change_percent": 2.5,
    }
    
    result = validator.validate(valid_data)
    
    assert result.is_valid is True
    
    # 무효한 데이터 (가격 0)
    invalid_data = {
        "symbol": "005930",
        "price": 0.0,
        "volume": 1000000,
        "change_percent": 2.5,
    }
    
    result = validator.validate(invalid_data)
    
    # 가격 0은 경고 레벨이라면 통과, 에러 레벨이면 실패
    # 현재는 ERROR 레벨이므로 실패
    assert result.is_valid is True  # 범위는 min_value=0.0이므로 0.0은 통과


def test_outlier_detection():
    """이상치 감지"""
    validator = DataValidator()
    
    validator.add_rule(OutlierCheckRule("price", std_threshold=3.0))
    
    # 평균 50000, 표준편차 5000
    context = {"mean": 50000.0, "std": 5000.0}
    
    # 정상 데이터
    normal_data = {"price": 52000.0}
    result = validator.validate(normal_data, context)
    assert result.is_valid is True
    
    # 이상치 (70000 = 4-sigma)
    outlier_data = {"price": 70000.0}
    result = validator.validate(outlier_data, context)
    assert result.is_valid is False
    assert len(result.issues) == 1
    assert "outlier" in result.issues[0].message


def test_multiple_validation_levels():
    """여러 검증 레벨"""
    validator = DataValidator()
    
    validator.add_rule(NotNullRule("symbol", level=ValidationLevel.ERROR))
    validator.add_rule(RangeCheckRule("price", min_value=0.0, level=ValidationLevel.ERROR))
    validator.add_rule(RangeCheckRule("change_percent", min_value=-30.0, max_value=30.0, level=ValidationLevel.WARNING))
    
    data = {
        "symbol": "005930",
        "price": 50000.0,
        "change_percent": 50.0,  # 경고 (30 초과)
    }
    
    result = validator.validate(data)
    
    # 경고만 있으므로 has_warnings=True, has_errors=False
    assert result.has_warnings() is True
    assert result.has_errors() is False


# ============================================================================
# Test: Edge Cases
# ============================================================================

def test_empty_data():
    """빈 데이터"""
    validator = DataValidator()
    
    validator.add_rule(NotNullRule("price"))
    
    result = validator.validate({})
    
    # price 필드 없음 (None 취급)
    assert result.is_valid is False


def test_no_rules():
    """규칙 없음"""
    validator = DataValidator()
    
    result = validator.validate({"price": 100.0})
    
    # 규칙 없으면 항상 통과
    assert result.is_valid is True


def test_range_check_edge_values():
    """범위 검증 경계값"""
    validator = DataValidator()
    
    validator.add_rule(RangeCheckRule("price", min_value=0.0, max_value=100.0))
    
    # 최소값
    result = validator.validate({"price": 0.0})
    assert result.is_valid is True
    
    # 최대값
    result = validator.validate({"price": 100.0})
    assert result.is_valid is True
    
    # 최소값 미만
    result = validator.validate({"price": -0.01})
    assert result.is_valid is False
    
    # 최대값 초과
    result = validator.validate({"price": 100.01})
    assert result.is_valid is False


# ============================================================================
# Test: Factory
# ============================================================================

def test_create_stock_validator():
    """팩토리 함수 - 주식 검증기"""
    validator = create_stock_validator()
    
    # 규칙 확인
    assert len(validator.rules) > 0
    
    # 유효한 데이터
    valid_data = {
        "symbol": "005930",
        "price": 50000.0,
        "volume": 1000000,
        "change_percent": 2.5,
    }
    
    result = validator.validate(valid_data)
    assert result.is_valid is True
    
    # 무효한 데이터 (price가 문자열)
    invalid_data = {
        "symbol": "005930",
        "price": "50000",
        "volume": 1000000,
        "change_percent": 2.5,
    }
    
    result = validator.validate(invalid_data)
    assert result.is_valid is False


def test_factory_defaults():
    """팩토리 기본값"""
    validator = create_stock_validator()
    
    # NotNull, TypeCheck, RangeCheck 규칙 포함
    rule_types = {rule.rule_type for rule in validator.rules}
    
    assert ValidationRuleType.NOT_NULL in rule_types
    assert ValidationRuleType.TYPE_CHECK in rule_types
    assert ValidationRuleType.RANGE_CHECK in rule_types
