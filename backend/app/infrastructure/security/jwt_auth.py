"""
Security Module - JWT Authentication, Authorization, and Password Hashing
Implements OAuth2 password bearer flow with role-based access control
"""
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any

# Fix passlib 1.7.4 compatibility with bcrypt 4.x
# passlib tries to read bcrypt.__about__.__version__ which doesn't exist in bcrypt>=4
import bcrypt as _bcrypt_mod
from shared.core.timezone import KST
if not hasattr(_bcrypt_mod, '__about__'):
    _bcrypt_mod.__about__ = type('about', (), {'__version__': _bcrypt_mod.__version__})()

from passlib.context import CryptContext
from jose import JWTError, jwt
from pydantic import BaseModel, ConfigDict, Field

from shared.core.config import settings
from shared.core.logger import get_logger
from shared.core.exceptions import TradingPlatformError

logger = get_logger(__name__)


# ============================================================================
# CONFIGURATION
# ============================================================================

# JWT Settings (from environment) -- validated lazily to allow safe import
ALGORITHM: str = getattr(settings, 'jwt_algorithm', 'HS256')
ACCESS_TOKEN_EXPIRE_MINUTES: int = getattr(settings, 'jwt_access_token_expire_minutes', 30)
REFRESH_TOKEN_EXPIRE_DAYS: int = 7


def _get_secret_key() -> str:
    """Return the JWT secret key, raising immediately if not configured.

    Reads from settings on every call so that environment variable changes
    (e.g. key rotation) are picked up without restarting the process.
    """
    key = getattr(settings, 'jwt_secret_key', '')
    if not key or 'change-me' in key.lower():
        raise TradingPlatformError(
            "JWT_SECRET_KEY is not configured. "
            "Set the JWT_SECRET_KEY environment variable (min 32 chars)."
        )
    return key

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ============================================================================
# SCHEMAS
# ============================================================================

class TokenData(BaseModel):
    """JWT token payload data"""
    username: str
    user_id: Optional[int] = None
    scopes: List[str] = Field(default_factory=list)
    exp: Optional[datetime] = None
    iat: Optional[datetime] = None
    

class Token(BaseModel):
    """JWT token response"""
    access_token: str
    token_type: str = "bearer"
    expires_in: int = ACCESS_TOKEN_EXPIRE_MINUTES * 60  # seconds


class TokenWithRefresh(Token):
    """JWT token response with refresh token"""
    refresh_token: str


class User(BaseModel):
    """User model"""
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    full_name: Optional[str] = None
    is_active: bool = True
    scopes: List[str] = Field(default_factory=list)


class UserInDB(User):
    """User model with hashed password for database storage"""
    hashed_password: str


# ============================================================================
# PASSWORD UTILITIES
# ============================================================================

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a password against its hash
    
    Args:
        plain_password: Plain text password
        hashed_password: Hashed password from database
        
    Returns:
        True if password matches, False otherwise
    """
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """
    Hash a password for storage
    
    Args:
        password: Plain text password
        
    Returns:
        Hashed password string
    """
    return pwd_context.hash(password)


# ============================================================================
# JWT TOKEN UTILITIES
# ============================================================================

def create_access_token(
    data: Dict[str, Any],
    expires_delta: Optional[timedelta] = None
) -> str:
    """
    Create JWT access token
    
    Args:
        data: Data to encode in token (must include 'sub' for username)
        expires_delta: Custom token expiration time
        
    Returns:
        Encoded JWT token string
        
    Example:
        token = create_access_token(
            data={"sub": "user123", "scopes": ["read", "trade"]}
        )
    """
    to_encode = data.copy()
    
    if expires_delta:
        expire = datetime.now(KST) + expires_delta
    else:
        expire = datetime.now(KST) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode.update({
        "exp": expire,
        "iat": datetime.now(KST),  # Issued at
        "type": "access"
    })
    
    try:
        encoded_jwt = jwt.encode(to_encode, _get_secret_key(), algorithm=ALGORITHM)
        logger.debug(f"Created access token for user: {data.get('sub')}")
        return encoded_jwt
    except Exception as e:
        logger.error(f"Error creating access token: {e}")
        raise TradingPlatformError(f"Token creation failed: {e}", "AUTH_TOKEN_ERROR")


def create_reset_token(
    email: str,
    user_id: int,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a password-reset JWT token (type ``"reset"``, 1-hour expiry).

    Args:
        email: User e-mail used as the ``sub`` claim.
        user_id: User database PK embedded in the token.
        expires_delta: Custom expiry (default: 1 hour).

    Returns:
        Signed JWT string.
    """
    expire = datetime.now(KST) + (expires_delta or timedelta(hours=1))
    to_encode: Dict[str, Any] = {
        "sub": email,
        "user_id": user_id,
        "type": "reset",
        "exp": expire,
        "iat": datetime.now(KST),
    }
    try:
        encoded_jwt = jwt.encode(to_encode, _get_secret_key(), algorithm=ALGORITHM)
        logger.debug("Created reset token for email: %s", email)
        return encoded_jwt
    except Exception as e:
        logger.error("Error creating reset token: %s", e)
        raise TradingPlatformError(f"Reset token creation failed: {e}", "AUTH_TOKEN_ERROR")


def create_verification_token(
    email: str,
    user_id: int,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create an email-verification JWT token (type ``"verify"``, 24-hour expiry).

    Args:
        email: User e-mail used as the ``sub`` claim.
        user_id: User database PK embedded in the token.
        expires_delta: Custom expiry (default: 24 hours).

    Returns:
        Signed JWT string.
    """
    expire = datetime.now(KST) + (expires_delta or timedelta(hours=24))
    to_encode: Dict[str, Any] = {
        "sub": email,
        "user_id": user_id,
        "type": "verify",
        "exp": expire,
        "iat": datetime.now(KST),
    }
    try:
        encoded_jwt = jwt.encode(to_encode, _get_secret_key(), algorithm=ALGORITHM)
        logger.debug("Created verification token for email: %s", email)
        return encoded_jwt
    except Exception as e:
        logger.error("Error creating verification token: %s", e)
        raise TradingPlatformError(f"Verification token creation failed: {e}", "AUTH_TOKEN_ERROR")


def create_refresh_token(
    data: Dict[str, Any],
    expires_delta: Optional[timedelta] = None
) -> str:
    """
    Create JWT refresh token
    
    Args:
        data: Data to encode in token (must include 'sub' for username)
        expires_delta: Custom token expiration time
        
    Returns:
        Encoded JWT refresh token string
    """
    to_encode = data.copy()
    
    if expires_delta:
        expire = datetime.now(KST) + expires_delta
    else:
        expire = datetime.now(KST) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    
    to_encode.update({
        "exp": expire,
        "iat": datetime.now(KST),
        "type": "refresh"
    })
    
    try:
        encoded_jwt = jwt.encode(to_encode, _get_secret_key(), algorithm=ALGORITHM)
        logger.debug(f"Created refresh token for user: {data.get('sub')}")
        return encoded_jwt
    except Exception as e:
        logger.error(f"Error creating refresh token: {e}")
        raise TradingPlatformError(f"Refresh token creation failed: {e}", "AUTH_TOKEN_ERROR")


def decode_token(token: str, token_type: str = "access") -> TokenData:
    """
    Decode and validate JWT token
    
    Args:
        token: JWT token string
        token_type: Expected token type ("access" or "refresh")
        
    Returns:
        TokenData object with username, scopes, expiration
        
    Raises:
        TradingPlatformError: If token is invalid, expired, or wrong type
    """
    try:
        payload = jwt.decode(token, _get_secret_key(), algorithms=[ALGORITHM])
        
        # Validate token type
        if payload.get("type") != token_type:
            raise TradingPlatformError(
                f"Invalid token type. Expected '{token_type}', got '{payload.get('type')}'",
                "AUTH_INVALID_TOKEN"
            )
        
        # Extract data
        username: str = payload.get("sub")
        user_id: Optional[int] = payload.get("user_id")
        scopes: List[str] = payload.get("scopes", [])
        exp: Optional[float] = payload.get("exp")
        
        if username is None:
            raise TradingPlatformError("Token missing 'sub' claim", "AUTH_INVALID_TOKEN")
        
        exp_datetime = datetime.fromtimestamp(exp, tz=KST) if exp else None
        iat_raw: Optional[float] = payload.get("iat")
        iat_datetime = datetime.fromtimestamp(iat_raw, tz=KST) if iat_raw else None
        
        token_data = TokenData(
            username=username,
            user_id=user_id,
            scopes=scopes,
            exp=exp_datetime,
            iat=iat_datetime
        )
        
        logger.debug(f"Successfully decoded {token_type} token for user: {username}")
        return token_data
        
    except jwt.ExpiredSignatureError:
        logger.debug(f"Expired {token_type} token")
        raise TradingPlatformError(f"{token_type.capitalize()} token has expired", "AUTH_TOKEN_EXPIRED")
    
    except jwt.JWTClaimsError as e:
        logger.warning(f"JWT claims error: {e}")
        raise TradingPlatformError(f"Invalid token claims: {e}", "AUTH_INVALID_TOKEN")
    
    except JWTError as e:
        logger.error(f"JWT decode error: {e}")
        raise TradingPlatformError(f"Could not validate credentials: {e}", "AUTH_INVALID_CREDENTIALS")


def create_token_pair(username: str, user_id: int, scopes: List[str]) -> TokenWithRefresh:
    """
    Create both access and refresh tokens
    
    Args:
        username: Username to encode
        user_id: User ID to encode
        scopes: List of permission scopes
        
    Returns:
        TokenWithRefresh object containing both tokens
    """
    token_data = {
        "sub": username,
        "user_id": user_id,
        "scopes": scopes
    }
    
    access_token = create_access_token(data=token_data)
    refresh_token = create_refresh_token(data=token_data)
    
    return TokenWithRefresh(
        access_token=access_token,
        refresh_token=refresh_token
    )


# ============================================================================
# SCOPE/PERMISSION UTILITIES
# ============================================================================

class Scopes:
    """Available permission scopes"""
    READ = "read"  # View data
    TRADE = "trade"  # Execute trades
    ADMIN = "admin"  # Full access
    
    ALL = [READ, TRADE, ADMIN]


def has_scope(user_scopes: List[str], required_scope: str) -> bool:
    """
    Check if user has required scope
    
    Args:
        user_scopes: List of user's current scopes
        required_scope: Scope required for action
        
    Returns:
        True if user has scope or ADMIN, False otherwise
    """
    return required_scope in user_scopes or Scopes.ADMIN in user_scopes


def validate_scopes(user_scopes: List[str], required_scopes: List[str]) -> bool:
    """
    Validate user has all required scopes
    
    Args:
        user_scopes: List of user's current scopes
        required_scopes: List of required scopes
        
    Returns:
        True if user has all required scopes or ADMIN, False otherwise
    """
    if Scopes.ADMIN in user_scopes:
        return True
    
    return all(scope in user_scopes for scope in required_scopes)
