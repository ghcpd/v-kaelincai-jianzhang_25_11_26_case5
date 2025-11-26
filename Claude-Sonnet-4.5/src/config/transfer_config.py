"""
Transfer Configuration

Centralized configuration for the transfer module.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class TransferConfig:
    """Configuration for transfer operations."""
    
    # Validation Limits
    MIN_TRANSFER_AMOUNT: float = 0.01
    MAX_TRANSFER_AMOUNT: float = 10000.00
    DAILY_TRANSFER_LIMIT_PER_USER: float = 50000.00
    
    # Timeouts (seconds)
    LEDGER_TIMEOUT_SECONDS: float = 10.0
    VALIDATION_TIMEOUT_SECONDS: float = 5.0
    COMPENSATION_TIMEOUT_SECONDS: float = 15.0
    
    # Retry Policy
    MAX_RETRY_ATTEMPTS: int = 3
    RETRY_BACKOFF_MULTIPLIER: float = 2.0
    INITIAL_RETRY_DELAY_SECONDS: float = 1.0
    
    # Circuit Breaker
    CIRCUIT_BREAKER_FAILURE_THRESHOLD: int = 5
    CIRCUIT_BREAKER_RECOVERY_TIMEOUT: int = 60
    
    # Reconciliation
    RECONCILIATION_INTERVAL_SECONDS: int = 300  # 5 minutes
    STALE_TRANSACTION_THRESHOLD_SECONDS: int = 120  # 2 minutes
    
    # Logging
    LOG_LEVEL: str = "INFO"
    ENABLE_AUDIT_LOGGING: bool = True
    MASK_ACCOUNT_NUMBERS: bool = True
    
    # Environment
    ENVIRONMENT: str = "development"  # development, staging, production
    
    @classmethod
    def for_environment(cls, environment: str) -> "TransferConfig":
        """Create configuration for specific environment."""
        config = cls()
        config.ENVIRONMENT = environment
        
        if environment == "production":
            config.MAX_RETRY_ATTEMPTS = 5
            config.LEDGER_TIMEOUT_SECONDS = 15.0
            config.LOG_LEVEL = "WARNING"
        elif environment == "staging":
            config.MAX_RETRY_ATTEMPTS = 3
            config.LEDGER_TIMEOUT_SECONDS = 10.0
            config.LOG_LEVEL = "INFO"
        else:  # development
            config.MAX_RETRY_ATTEMPTS = 3
            config.LEDGER_TIMEOUT_SECONDS = 5.0
            config.LOG_LEVEL = "DEBUG"
        
        return config
    
    def to_dict(self) -> dict:
        """Convert configuration to dictionary."""
        return {
            "min_transfer_amount": self.MIN_TRANSFER_AMOUNT,
            "max_transfer_amount": self.MAX_TRANSFER_AMOUNT,
            "daily_transfer_limit": self.DAILY_TRANSFER_LIMIT_PER_USER,
            "ledger_timeout_seconds": self.LEDGER_TIMEOUT_SECONDS,
            "max_retry_attempts": self.MAX_RETRY_ATTEMPTS,
            "environment": self.ENVIRONMENT
        }


# Default configuration
DEFAULT_CONFIG = TransferConfig()
