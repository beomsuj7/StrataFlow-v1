"""
Professional Secrets Management System

This module provides:
- Secure credential storage and retrieval
- Environment variable validation
- Secrets rotation support
- Encryption at rest
- Audit logging for credential access

Migrated from: src/shared/secrets_manager.py
"""
import os
import secrets
from typing import Optional, Dict, Any
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.backends import default_backend
import base64

from shared.core.logger import get_logger
from shared.core.timezone import KST

logger = get_logger(__name__)


# ============================================================================
# ENCRYPTION UTILITIES
# ============================================================================
class CredentialEncryption:
    """
    Encrypt/decrypt credentials at rest using Fernet (symmetric encryption).
    
    Uses PBKDF2 to derive encryption key from master password.
    """
    
    def __init__(self, master_key: Optional[str] = None):
        """
        Initialize encryption with master key.
        
        Args:
            master_key: Master encryption key. If not provided, generates new one.
                       In production, this should come from secure key management.
        """
        if master_key:
            self.master_key = master_key.encode()
        else:
            # Generate from environment or create new
            env_key = os.getenv("MASTER_ENCRYPTION_KEY")
            if env_key:
                self.master_key = env_key.encode()
            else:
                # In production, a missing key is a fatal configuration error.
                env = os.getenv("ENVIRONMENT", "development").lower()
                if env in ("production", "prod", "staging"):
                    raise RuntimeError(
                        "MASTER_ENCRYPTION_KEY is not set. "
                        "This is required in production/staging. "
                        "Set the environment variable before starting the application."
                    )
                logger.warning(
                    "No master encryption key found. Generating temporary key. "
                    "Set MASTER_ENCRYPTION_KEY environment variable for production."
                )
                self.master_key = Fernet.generate_key()
        
        # Derive Fernet key from master key
        self.fernet = self._create_fernet()
    
    # Salt length for per-secret random salts
    SALT_LENGTH = 16
    
    def _derive_fernet(self, salt: bytes) -> Fernet:
        """Derive a Fernet cipher from master key and given salt"""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
            backend=default_backend()
        )
        key = base64.urlsafe_b64encode(kdf.derive(self.master_key))
        return Fernet(key)
    
    def _create_fernet(self) -> Fernet:
        """Create legacy Fernet cipher (for decrypting old data without random salt)"""
        return self._derive_fernet(b'trading_system_salt_v1')
    
    def encrypt(self, plaintext: str) -> str:
        """
        Encrypt plaintext credential with a per-secret random salt.
        
        The salt is prepended to the ciphertext so decrypt() can recover it.
        
        Args:
            plaintext: Credential in plain text
        
        Returns:
            Base64-encoded salt+encrypted credential
        """
        salt = secrets.token_bytes(self.SALT_LENGTH)
        fernet = self._derive_fernet(salt)
        encrypted = fernet.encrypt(plaintext.encode())
        # Prepend salt to encrypted data
        return base64.b64encode(salt + encrypted).decode()
    
    def decrypt(self, encrypted_text: str) -> str:
        """
        Decrypt encrypted credential.
        
        Tries per-secret salt first, falls back to legacy static salt.
        
        Args:
            encrypted_text: Base64-encoded encrypted credential
        
        Returns:
            Decrypted plaintext
        """
        raw = base64.b64decode(encrypted_text.encode())
        
        # Try new format: first SALT_LENGTH bytes are the random salt
        if len(raw) > self.SALT_LENGTH:
            salt = raw[:self.SALT_LENGTH]
            ciphertext = raw[self.SALT_LENGTH:]
            try:
                fernet = self._derive_fernet(salt)
                return fernet.decrypt(ciphertext).decode()
            except Exception:  # noqa: BLE001 -- intentional fallback to legacy format
                pass  # Fall through to legacy decryption
        
        # Legacy format: no prepended salt, use static salt
        logger.warning(
            "Decrypting credential with LEGACY static salt -- "
            "re-encrypt with CredentialEncryption.encrypt() to migrate."
        )
        return self.fernet.decrypt(raw).decode()


# ============================================================================
# SECRETS MANAGER
# ============================================================================
@dataclass
class SecretMetadata:
    """Metadata for secret tracking"""
    key: str
    created_at: datetime
    last_accessed: Optional[datetime] = None
    access_count: int = 0
    rotation_due: Optional[datetime] = None


class SecretsManager:
    """
    Centralized secrets management with audit trail.
    
    Features:
    - Validation of required secrets
    - Encrypted storage
    - Access auditing
    - Rotation reminders
    """
    
    def __init__(self, encryption_enabled: bool = True):
        self.encryption_enabled = encryption_enabled
        if encryption_enabled:
            self.encryptor = CredentialEncryption()
        
        self.secrets: Dict[str, str] = {}
        self.metadata: Dict[str, SecretMetadata] = {}
        
        # Load secrets from environment
        self._load_from_environment()
    
    def _load_from_environment(self):
        """Load and validate secrets from environment variables"""
        required_secrets = {
            "DB_HOST": "Database host",
            "DB_PORT": "Database port",
            "DB_NAME": "Database name",
            "DB_USER": "Database user",
            "DB_PASSWORD": "Database password",
            "KIS_APP_KEY": "KIS API application key",
            "KIS_APP_SECRET": "KIS API secret",
            "KIS_ACCOUNT_NO": "KIS account number",
        }
        
        optional_secrets = {
            "ELASTICSEARCH_URL": "Elasticsearch URL",
            "MASTER_ENCRYPTION_KEY": "Master encryption key",
            "JWT_SECRET": "JWT signing secret",
        }
        
        missing_required = []
        
        for key, description in required_secrets.items():
            value = os.getenv(key)
            if not value:
                missing_required.append(f"{key} ({description})")
                logger.error(f"??Missing required secret: {key}")
            else:
                # Encrypt and store
                if self.encryption_enabled and key.endswith(("PASSWORD", "SECRET", "KEY")):
                    value = self.encryptor.encrypt(value)
                
                self.secrets[key] = value
                self.metadata[key] = SecretMetadata(
                    key=key,
                    created_at=datetime.now(KST),
                    rotation_due=datetime.now(KST) + timedelta(days=90)  # 90-day rotation
                )
                logger.info(f"??Loaded secret: {key}")
        
        # Load optional secrets
        for key, description in optional_secrets.items():
            value = os.getenv(key)
            if value:
                if self.encryption_enabled and key.endswith(("PASSWORD", "SECRET", "KEY")):
                    value = self.encryptor.encrypt(value)
                
                self.secrets[key] = value
                self.metadata[key] = SecretMetadata(
                    key=key,
                    created_at=datetime.now(KST)
                )
                logger.info(f"??Loaded optional secret: {key}")
        
        if missing_required:
            raise ValueError(
                f"Missing required secrets:\\n" + "\\n".join(missing_required) +
                "\\n\\nPlease set these environment variables before starting the application."
            )
    
    def get(self, key: str, default: Optional[str] = None) -> Optional[str]:
        """
        Get secret value with audit logging.
        
        Args:
            key: Secret key
            default: Default value if not found
        
        Returns:
            Secret value (decrypted if encrypted)
        """
        if key not in self.secrets:
            if default is not None:
                return default
            raise KeyError(f"Secret not found: {key}")
        
        # Update access metadata
        metadata = self.metadata.get(key)
        if metadata:
            metadata.last_accessed = datetime.now(KST)
            metadata.access_count += 1
            
            # Check if rotation is due
            if metadata.rotation_due and datetime.now(KST) > metadata.rotation_due:
                logger.warning(
                    f"?�️ Secret rotation overdue for: {key} "
                    f"(due: {metadata.rotation_due.strftime('%Y-%m-%d')})"
                )
        
        # Decrypt if encrypted
        value = self.secrets[key]
        if self.encryption_enabled and key.endswith(("PASSWORD", "SECRET", "KEY")):
            try:
                value = self.encryptor.decrypt(value)
            except Exception as e:
                logger.error(f"Failed to decrypt secret {key}: {e}")
                raise
        
        # Audit log (but don't log the actual secret)
        logger.debug(f"Secret accessed: {key}")
        
        return value
    
    def set(self, key: str, value: str, rotation_days: int = 90):
        """
        Set a new secret value.
        
        Args:
            key: Secret key
            value: Secret value (will be encrypted if sensitive)
            rotation_days: Days until rotation is due
        """
        # Encrypt if sensitive
        stored_value = value
        if self.encryption_enabled and key.endswith(("PASSWORD", "SECRET", "KEY")):
            stored_value = self.encryptor.encrypt(value)
        
        self.secrets[key] = stored_value
        self.metadata[key] = SecretMetadata(
            key=key,
            created_at=datetime.now(KST),
            rotation_due=datetime.now(KST) + timedelta(days=rotation_days)
        )
        
        logger.info(f"??Secret updated: {key}")
    

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================
def get_secret(key: str, default: Optional[str] = None, secrets_manager_instance: Optional[SecretsManager] = None) -> Optional[str]:
    """
    Get secret value from secrets manager.
    
    Args:
        key: Secret key
        default: Default value if not found
        secrets_manager_instance: Optional SecretsManager instance (if not provided, will create new)
    
    Returns:
        Secret value
    """
    if secrets_manager_instance is None:
        secrets_manager_instance = SecretsManager(encryption_enabled=True)
    
    return secrets_manager_instance.get(key, default)


def get_database_url(secrets_manager_instance: Optional[SecretsManager] = None) -> str:
    """Get database connection URL with credentials from secrets manager"""
    if secrets_manager_instance is None:
        secrets_manager_instance = SecretsManager(encryption_enabled=True)
    
    host = secrets_manager_instance.get("DB_HOST")
    port = secrets_manager_instance.get("DB_PORT")
    name = secrets_manager_instance.get("DB_NAME")
    user = secrets_manager_instance.get("DB_USER")
    password = secrets_manager_instance.get("DB_PASSWORD")
    
    return f"postgresql://{user}:{password}@{host}:{port}/{name}"
