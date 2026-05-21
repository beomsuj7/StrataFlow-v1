"""
Data Validation Pipeline

?집 ?이??검??이?라??

기능:
- Null/??감?
- ?상?Outlier) 감?
- ???검?
- 범위 검?
- 중복 감?
"""

from dataclasses import dataclass, field
from typing import Any, List, Optional, Dict, Callable
from enum import Enum
from datetime import datetime, timezone
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class ValidationLevel(Enum):
    """(docstring)"""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class ValidationRuleType(Enum):
    """(docstring)"""
    NOT_NULL = "not_null"
    TYPE_CHECK = "type_check"
    RANGE_CHECK = "range_check"
    OUTLIER_CHECK = "outlier_check"
    CUSTOM = "custom"


@dataclass
class ValidationIssue:
    """(docstring)"""
    field_name: str
    rule_type: ValidationRuleType
    level: ValidationLevel
    message: str
    actual_value: Any
    expected_value: Optional[Any] = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(KST))


@dataclass
class ValidationResult:
    """(docstring)"""
    is_valid: bool
    issues: List[ValidationIssue] = field(default_factory=list)
    
    def has_errors(self) -> bool:
        """(docstring)"""
        return any(
            issue.level in [ValidationLevel.ERROR, ValidationLevel.CRITICAL]
            for issue in self.issues
        )
    
    def has_warnings(self) -> bool:
        """(docstring)"""
        return any(
            issue.level == ValidationLevel.WARNING
            for issue in self.issues
        )
    
    def get_issues_by_level(self, level: ValidationLevel) -> List[ValidationIssue]:
        """(docstring)"""
        return [issue for issue in self.issues if issue.level == level]


class ValidationRule:
    """(docstring)"""
    
    def __init__(
        self,
        field_name: str,
        rule_type: ValidationRuleType,
        level: ValidationLevel = ValidationLevel.ERROR,
    ):
        """
        Args:
            field_name: ?드?
            rule_type: 규칙 ?형
            level: 검??벨
        """
        self.field_name = field_name
        self.rule_type = rule_type
        self.level = level
    
    def validate(self, value: Any, context: Optional[Dict[str, Any]] = None) -> Optional[ValidationIssue]:
        """
        검??행
        
        Args:
            value: 검증할 ?
            context: 추? 컨텍?트
        
        Returns:
            검??슈 (문제 ?으?None)
        """
        raise NotImplementedError


class NotNullRule(ValidationRule):
    """(docstring)"""
    
    def __init__(self, field_name: str, level: ValidationLevel = ValidationLevel.ERROR):
        super().__init__(field_name, ValidationRuleType.NOT_NULL, level)
    
    def validate(self, value: Any, context: Optional[Dict[str, Any]] = None) -> Optional[ValidationIssue]:
        """(docstring)"""
        if value is None or value == "":
            return ValidationIssue(
                field_name=self.field_name,
                rule_type=self.rule_type,
                level=self.level,
                message=f"{self.field_name} must not be null or empty",
                actual_value=value,
            )
        
        return None


class TypeCheckRule(ValidationRule):
    """(docstring)"""
    
    def __init__(
        self,
        field_name: str,
        expected_type: type,
        level: ValidationLevel = ValidationLevel.ERROR,
    ):
        """
        Args:
            field_name: ?드?
            expected_type: 기? ???
            level: 검??벨
        """
        super().__init__(field_name, ValidationRuleType.TYPE_CHECK, level)
        self.expected_type = expected_type
    
    def validate(self, value: Any, context: Optional[Dict[str, Any]] = None) -> Optional[ValidationIssue]:
        """(docstring)"""
        if value is None:
            return None  # Null? NotNullRule?서 처리
        
        if not isinstance(value, self.expected_type):
            return ValidationIssue(
                field_name=self.field_name,
                rule_type=self.rule_type,
                level=self.level,
                message=f"{self.field_name} must be {self.expected_type.__name__}, got {type(value).__name__}",
                actual_value=value,
                expected_value=self.expected_type.__name__,
            )
        
        return None


class RangeCheckRule(ValidationRule):
    """(docstring)"""
    
    def __init__(
        self,
        field_name: str,
        min_value: Optional[float] = None,
        max_value: Optional[float] = None,
        level: ValidationLevel = ValidationLevel.WARNING,
    ):
        """
        Args:
            field_name: ?드?
            min_value: 최소?
            max_value: 최??
            level: 검??벨
        """
        super().__init__(field_name, ValidationRuleType.RANGE_CHECK, level)
        self.min_value = min_value
        self.max_value = max_value
    
    def validate(self, value: Any, context: Optional[Dict[str, Any]] = None) -> Optional[ValidationIssue]:
        """(docstring)"""
        if value is None:
            return None
        
        try:
            numeric_value = float(value)
            
            if self.min_value is not None and numeric_value < self.min_value:
                return ValidationIssue(
                    field_name=self.field_name,
                    rule_type=self.rule_type,
                    level=self.level,
                    message=f"{self.field_name} is below minimum ({self.min_value})",
                    actual_value=numeric_value,
                    expected_value=f">= {self.min_value}",
                )
            
            if self.max_value is not None and numeric_value > self.max_value:
                return ValidationIssue(
                    field_name=self.field_name,
                    rule_type=self.rule_type,
                    level=self.level,
                    message=f"{self.field_name} is above maximum ({self.max_value})",
                    actual_value=numeric_value,
                    expected_value=f"<= {self.max_value}",
                )
        
        except (ValueError, TypeError):
            return ValidationIssue(
                field_name=self.field_name,
                rule_type=self.rule_type,
                level=self.level,
                message=f"{self.field_name} is not numeric",
                actual_value=value,
            )
        
        return None


class OutlierCheckRule(ValidationRule):
    """(docstring)"""
    
    def __init__(
        self,
        field_name: str,
        std_threshold: float = 3.0,
        level: ValidationLevel = ValidationLevel.WARNING,
    ):
        """
        Args:
            field_name: ?드?
            std_threshold: ???차 ?계?(3.0 = 3-sigma)
            level: 검??벨
        """
        super().__init__(field_name, ValidationRuleType.OUTLIER_CHECK, level)
        self.std_threshold = std_threshold
    
    def validate(self, value: Any, context: Optional[Dict[str, Any]] = None) -> Optional[ValidationIssue]:
        """(docstring)"""
        if value is None or context is None:
            return None
        
        # 컨텍?트?서 ?균, ???차 가?오?
        mean = context.get("mean")
        std = context.get("std")
        
        if mean is None or std is None or std == 0:
            return None
        
        try:
            numeric_value = float(value)
            
            # Z-score 계산
            z_score = abs(numeric_value - mean) / std
            
            if z_score > self.std_threshold:
                return ValidationIssue(
                    field_name=self.field_name,
                    rule_type=self.rule_type,
                    level=self.level,
                    message=f"{self.field_name} is an outlier (z-score: {z_score:.2f})",
                    actual_value=numeric_value,
                    expected_value=f"within {self.std_threshold}-sigma",
                )
        
        except (ValueError, TypeError):
            pass
        
        return None


class CustomRule(ValidationRule):
    """(docstring)"""
    
    def __init__(
        self,
        field_name: str,
        validator: Callable[[Any], bool],
        message: str,
        level: ValidationLevel = ValidationLevel.WARNING,
    ):
        """
        Args:
            field_name: ?드?
            validator: 검??수 (True??과, False??패)
            message: ?패 메시지
            level: 검??벨
        """
        super().__init__(field_name, ValidationRuleType.CUSTOM, level)
        self.validator = validator
        self.message = message
    
    def validate(self, value: Any, context: Optional[Dict[str, Any]] = None) -> Optional[ValidationIssue]:
        """(docstring)"""
        try:
            if not self.validator(value):
                return ValidationIssue(
                    field_name=self.field_name,
                    rule_type=self.rule_type,
                    level=self.level,
                    message=self.message,
                    actual_value=value,
                )
        
        except Exception as e:
            return ValidationIssue(
                field_name=self.field_name,
                rule_type=self.rule_type,
                level=ValidationLevel.ERROR,
                message=f"Validation error: {e}",
                actual_value=value,
            )
        
        return None


class DataValidator:
    """(docstring)"""
    
    def __init__(self):
        """(docstring)"""
        self.rules: List[ValidationRule] = []
        
        # ?계
        self.total_validations = 0
        self.total_issues = 0
        self.issues_by_level: Dict[ValidationLevel, int] = {}
    
    def add_rule(self, rule: ValidationRule):
        """
        규칙 추?
        
        Args:
            rule: 검?규칙
        """
        self.rules.append(rule)
        logger.debug(f"Added validation rule: {rule.field_name} ({rule.rule_type.value})")
    
    def validate(self, data: Dict[str, Any], context: Optional[Dict[str, Any]] = None) -> ValidationResult:
        """
        ?이??검?
        
        Args:
            data: 검증할 ?이??
            context: 추? 컨텍?트 (?상?검증용)
        
        Returns:
            검?결과
        """
        issues = []
        
        for rule in self.rules:
            value = data.get(rule.field_name)
            issue = rule.validate(value, context)
            
            if issue:
                issues.append(issue)
                
                # ?계
                self.total_issues += 1
                self.issues_by_level[issue.level] = self.issues_by_level.get(issue.level, 0) + 1
                
                logger.warning(
                    f"Validation issue: {issue.field_name} - {issue.message} "
                    f"(level: {issue.level.value})"
                )
        
        self.total_validations += 1
        
        result = ValidationResult(
            is_valid=len(issues) == 0,
            issues=issues,
        )
        
        return result
    
    def validate_batch(
        self,
        data_list: List[Dict[str, Any]],
        context: Optional[Dict[str, Any]] = None,
    ) -> List[ValidationResult]:
        """
        배치 검?
        
        Args:
            data_list: ?이??리스??
            context: 추? 컨텍?트
        
        Returns:
            검?결과 리스??
        """
        results = []
        
        for data in data_list:
            result = self.validate(data, context)
            results.append(result)
        
        return results
    
    def get_statistics(self) -> Dict[str, Any]:
        """(docstring)"""
        return {
            "total_validations": self.total_validations,
            "total_issues": self.total_issues,
            "issues_by_level": {k.value: v for k, v in self.issues_by_level.items()},
        }


def create_stock_validator() -> DataValidator:
    """
    주식 ?이??검증기 ?성 (?토??수)
    
    Returns:
        DataValidator
    """
    validator = DataValidator()
    
    # ?수 ?드 검?
    validator.add_rule(NotNullRule("symbol"))
    validator.add_rule(NotNullRule("price"))
    
    # ???검?
    validator.add_rule(TypeCheckRule("price", float))
    validator.add_rule(TypeCheckRule("volume", int))
    
    # 범위 검?
    validator.add_rule(RangeCheckRule("price", min_value=0.0, level=ValidationLevel.ERROR))
    validator.add_rule(RangeCheckRule("volume", min_value=0.0, level=ValidationLevel.WARNING))
    validator.add_rule(RangeCheckRule("change_percent", min_value=-30.0, max_value=30.0, level=ValidationLevel.WARNING))
    
    return validator
