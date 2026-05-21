"""
ETL Data Validator

Comprehensive data quality checks before database persistence.

Features:
- Schema validation (type checking)
- Value range validation
- Null/missing field detection
- Duplicate detection
- Business rule validation
- Data anomaly detection
- Validation reporting

Usage:
    validator = DataValidator()
    
    # Validate single record
    result = validator.validate_ohlcv({
        "symbol": "005930",
        "open": 75000,
        "high": 76000,
        "low": 74500,
        "close": 75500,
        "volume": 15000000,
        "timestamp": datetime.now(KST)
    })
    
    # Batch validation
    results = validator.validate_batch(records, "ohlcv")
"""

from typing import Optional, List, Dict, Any, Literal, Callable
from datetime import datetime, timedelta, timezone
from dataclasses import dataclass, field
from enum import Enum
import re
from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


class ValidationLevel(Enum):
    """Validation severity levels"""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class ValidationResult:
    """Single validation result"""
    is_valid: bool
    level: ValidationLevel
    field: Optional[str] = None
    message: Optional[str] = None
    expected: Optional[Any] = None
    actual: Optional[Any] = None


@dataclass
class ValidationReport:
    """Aggregated validation report"""
    total_records: int
    valid_records: int
    invalid_records: int
    errors: List[ValidationResult] = field(default_factory=list)
    warnings: List[ValidationResult] = field(default_factory=list)
    
    @property
    def success_rate(self) -> float:
        """Calculate validation success rate"""
        if self.total_records == 0:
            return 0.0
        return (self.valid_records / self.total_records) * 100
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_records": self.total_records,
            "valid_records": self.valid_records,
            "invalid_records": self.invalid_records,
            "success_rate": round(self.success_rate, 2),
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
        }


class DataValidator:
    """
    ETL data validator with schema and business rule checks
    """
    
    def __init__(self):
        # Validation rules registry
        self.rules: Dict[str, List[Callable]] = {}
        
        # Register default validation rules
        self._register_default_rules()
    
    def _register_default_rules(self):
        """Register default validation rules for common data types"""
        
        # OHLCV data rules
        self.rules["ohlcv"] = [
            self._validate_ohlcv_schema,
            self._validate_ohlcv_ranges,
            self._validate_ohlcv_logic,
        ]
        
        # Order data rules
        self.rules["order"] = [
            self._validate_order_schema,
            self._validate_order_values,
        ]
        
        # User data rules
        self.rules["user"] = [
            self._validate_user_schema,
            self._validate_user_email,
        ]
    
    def validate(
        self,
        record: Dict[str, Any],
        data_type: str
    ) -> ValidationResult:
        """
        Validate single record
        
        Args:
            record: Data record to validate
            data_type: Type of data (ohlcv, order, user, etc.)
        
        Returns:
            ValidationResult
        """
        if data_type not in self.rules:
            return ValidationResult(
                is_valid=False,
                level=ValidationLevel.ERROR,
                message=f"Unknown data type: {data_type}"
            )
        
        # Run all validation rules for this data type
        for rule in self.rules[data_type]:
            result = rule(record)
            
            if not result.is_valid:
                return result
        
        # All rules passed
        return ValidationResult(
            is_valid=True,
            level=ValidationLevel.INFO,
            message="Validation passed"
        )
    
    def validate_batch(
        self,
        records: List[Dict[str, Any]],
        data_type: str,
        fail_fast: bool = False
    ) -> ValidationReport:
        """
        Validate batch of records
        
        Args:
            records: List of records to validate
            data_type: Type of data
            fail_fast: Stop on first error
        
        Returns:
            ValidationReport with aggregated results
        """
        report = ValidationReport(
            total_records=len(records),
            valid_records=0,
            invalid_records=0
        )
        
        for idx, record in enumerate(records):
            result = self.validate(record, data_type)
            
            if result.is_valid:
                report.valid_records += 1
            else:
                report.invalid_records += 1
                
                if result.level in [ValidationLevel.ERROR, ValidationLevel.CRITICAL]:
                    report.errors.append(result)
                    
                    if fail_fast:
                        logger.error(f"Validation failed at record {idx}: {result.message}")
                        break
                else:
                    report.warnings.append(result)
        
        # Log summary
        logger.info(
            f"Validation complete: {report.valid_records}/{report.total_records} "
            f"valid ({report.success_rate:.1f}%), "
            f"{len(report.errors)} errors, {len(report.warnings)} warnings"
        )
        
        return report
    
    # OHLCV Validation Rules
    
    def _validate_ohlcv_schema(self, record: Dict[str, Any]) -> ValidationResult:
        """Validate OHLCV schema (required fields and types)"""
        required_fields = {
            "symbol": str,
            "open": (int, float),
            "high": (int, float),
            "low": (int, float),
            "close": (int, float),
            "volume": int,
            "timestamp": datetime,
        }
        
        for field, expected_type in required_fields.items():
            # Check if field exists
            if field not in record:
                return ValidationResult(
                    is_valid=False,
                    level=ValidationLevel.CRITICAL,
                    field=field,
                    message=f"Missing required field: {field}"
                )
            
            # Check type
            value = record[field]
            
            if value is None:
                return ValidationResult(
                    is_valid=False,
                    level=ValidationLevel.ERROR,
                    field=field,
                    message=f"Field {field} is null"
                )
            
            if not isinstance(value, expected_type):
                return ValidationResult(
                    is_valid=False,
                    level=ValidationLevel.ERROR,
                    field=field,
                    message=f"Invalid type for {field}",
                    expected=expected_type,
                    actual=type(value)
                )
        
        return ValidationResult(is_valid=True, level=ValidationLevel.INFO)
    
    def _validate_ohlcv_ranges(self, record: Dict[str, Any]) -> ValidationResult:
        """Validate OHLCV value ranges"""
        
        # Prices must be positive
        for field in ["open", "high", "low", "close"]:
            value = record.get(field, 0)
            
            if value <= 0:
                return ValidationResult(
                    is_valid=False,
                    level=ValidationLevel.ERROR,
                    field=field,
                    message=f"Price {field} must be positive",
                    actual=value
                )
            
            # Reasonable price range (for Korean stocks: 100 ~ 10,000,000)
            if value < 100 or value > 10_000_000:
                return ValidationResult(
                    is_valid=False,
                    level=ValidationLevel.WARNING,
                    field=field,
                    message=f"Price {field} outside normal range",
                    actual=value,
                    expected="100 ~ 10,000,000"
                )
        
        # Volume must be non-negative
        volume = record.get("volume", 0)
        
        if volume < 0:
            return ValidationResult(
                is_valid=False,
                level=ValidationLevel.ERROR,
                field="volume",
                message="Volume cannot be negative",
                actual=volume
            )
        
        # Timestamp validation (not in future, not too old)
        timestamp = record.get("timestamp")
        
        if timestamp:
            now = datetime.now(KST)
            
            if timestamp > now:
                return ValidationResult(
                    is_valid=False,
                    level=ValidationLevel.ERROR,
                    field="timestamp",
                    message="Timestamp is in the future",
                    actual=timestamp
                )
            
            # Data older than 10 years is suspicious
            if timestamp < now - timedelta(days=3650):
                return ValidationResult(
                    is_valid=False,
                    level=ValidationLevel.WARNING,
                    field="timestamp",
                    message="Timestamp is very old (>10 years)",
                    actual=timestamp
                )
        
        return ValidationResult(is_valid=True, level=ValidationLevel.INFO)
    
    def _validate_ohlcv_logic(self, record: Dict[str, Any]) -> ValidationResult:
        """Validate OHLCV business logic"""
        
        open_price = record.get("open", 0)
        high = record.get("high", 0)
        low = record.get("low", 0)
        close = record.get("close", 0)
        
        # High must be >= all other prices
        if high < open_price or high < close or high < low:
            return ValidationResult(
                is_valid=False,
                level=ValidationLevel.ERROR,
                field="high",
                message="High must be >= open, close, low",
                actual=high,
                expected=f"max({open_price}, {close}, {low})"
            )
        
        # Low must be <= all other prices
        if low > open_price or low > close or low > high:
            return ValidationResult(
                is_valid=False,
                level=ValidationLevel.ERROR,
                field="low",
                message="Low must be <= open, close, high",
                actual=low,
                expected=f"min({open_price}, {close}, {high})"
            )
        
        # Check for price limit (Korean stocks: ±30% per day)
        price_change = abs(close - open_price)
        max_change = open_price * 0.30
        
        if price_change > max_change:
            return ValidationResult(
                is_valid=False,
                level=ValidationLevel.WARNING,
                field="close",
                message="Price change exceeds daily limit (>30%)",
                actual=price_change,
                expected=f"<= {max_change}"
            )
        
        return ValidationResult(is_valid=True, level=ValidationLevel.INFO)
    
    # Order Validation Rules
    
    def _validate_order_schema(self, record: Dict[str, Any]) -> ValidationResult:
        """Validate order schema"""
        required_fields = {
            "symbol": str,
            "side": str,
            "quantity": int,
            "price": (int, float),
        }
        
        for field, expected_type in required_fields.items():
            if field not in record:
                return ValidationResult(
                    is_valid=False,
                    level=ValidationLevel.CRITICAL,
                    field=field,
                    message=f"Missing required field: {field}"
                )
            
            if not isinstance(record[field], expected_type):
                return ValidationResult(
                    is_valid=False,
                    level=ValidationLevel.ERROR,
                    field=field,
                    message=f"Invalid type for {field}",
                    expected=expected_type,
                    actual=type(record[field])
                )
        
        return ValidationResult(is_valid=True, level=ValidationLevel.INFO)
    
    def _validate_order_values(self, record: Dict[str, Any]) -> ValidationResult:
        """Validate order values"""
        
        # Side must be buy or sell
        side = record.get("side", "").lower()
        
        if side not in ["buy", "sell"]:
            return ValidationResult(
                is_valid=False,
                level=ValidationLevel.ERROR,
                field="side",
                message="Side must be 'buy' or 'sell'",
                actual=side
            )
        
        # Quantity must be positive
        quantity = record.get("quantity", 0)
        
        if quantity <= 0:
            return ValidationResult(
                is_valid=False,
                level=ValidationLevel.ERROR,
                field="quantity",
                message="Quantity must be positive",
                actual=quantity
            )
        
        # Price must be positive
        price = record.get("price", 0)
        
        if price <= 0:
            return ValidationResult(
                is_valid=False,
                level=ValidationLevel.ERROR,
                field="price",
                message="Price must be positive",
                actual=price
            )
        
        return ValidationResult(is_valid=True, level=ValidationLevel.INFO)
    
    # User Validation Rules
    
    def _validate_user_schema(self, record: Dict[str, Any]) -> ValidationResult:
        """Validate user schema"""
        required_fields = {
            "email": str,
            "username": str,
        }
        
        for field, expected_type in required_fields.items():
            if field not in record:
                return ValidationResult(
                    is_valid=False,
                    level=ValidationLevel.CRITICAL,
                    field=field,
                    message=f"Missing required field: {field}"
                )
            
            if not isinstance(record[field], expected_type):
                return ValidationResult(
                    is_valid=False,
                    level=ValidationLevel.ERROR,
                    field=field,
                    message=f"Invalid type for {field}",
                    expected=expected_type,
                    actual=type(record[field])
                )
        
        return ValidationResult(is_valid=True, level=ValidationLevel.INFO)
    
    def _validate_user_email(self, record: Dict[str, Any]) -> ValidationResult:
        """Validate user email format"""
        email = record.get("email", "")
        
        # Basic email regex
        email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        
        if not re.match(email_pattern, email):
            return ValidationResult(
                is_valid=False,
                level=ValidationLevel.ERROR,
                field="email",
                message="Invalid email format",
                actual=email
            )
        
        return ValidationResult(is_valid=True, level=ValidationLevel.INFO)
    
    # Custom rule registration
    
    def register_rule(
        self,
        data_type: str,
        rule: Callable[[Dict[str, Any]], ValidationResult]
    ):
        """
        Register custom validation rule
        
        Args:
            data_type: Data type to apply rule to
            rule: Validation function
        """
        if data_type not in self.rules:
            self.rules[data_type] = []
        
        self.rules[data_type].append(rule)
        logger.info(f"Registered custom rule for {data_type}")
    
    # Utility methods
    
    def detect_duplicates(
        self,
        records: List[Dict[str, Any]],
        key_fields: List[str]
    ) -> List[Dict[str, Any]]:
        """
        Detect duplicate records based on key fields
        
        Args:
            records: List of records
            key_fields: Fields to use for duplicate detection
        
        Returns:
            List of duplicate records
        """
        seen = set()
        duplicates = []
        
        for record in records:
            # Create key tuple from key fields
            key = tuple(record.get(field) for field in key_fields)
            
            if key in seen:
                duplicates.append(record)
            else:
                seen.add(key)
        
        if duplicates:
            logger.warning(f"Found {len(duplicates)} duplicate records")
        
        return duplicates
    
    def sanitize(
        self,
        record: Dict[str, Any],
        data_type: str
    ) -> Dict[str, Any]:
        """
        Sanitize record (trim strings, normalize values, etc.)
        
        Args:
            record: Record to sanitize
            data_type: Data type
        
        Returns:
            Sanitized record
        """
        sanitized = record.copy()
        
        # Trim string fields
        for key, value in sanitized.items():
            if isinstance(value, str):
                sanitized[key] = value.strip()
        
        # Normalize specific fields based on data type
        if data_type == "ohlcv":
            # Ensure symbol is uppercase
            if "symbol" in sanitized:
                sanitized["symbol"] = sanitized["symbol"].upper()
        
        elif data_type == "order":
            # Normalize side to lowercase
            if "side" in sanitized:
                sanitized["side"] = sanitized["side"].lower()
        
        elif data_type == "user":
            # Lowercase email
            if "email" in sanitized:
                sanitized["email"] = sanitized["email"].lower()
        
        return sanitized
