"""
Data models for transfer state machine and audit logging
"""

from enum import Enum
from dataclasses import dataclass, asdict
from datetime import datetime
from typing import Optional, Dict, Any
import json


class TransferState(Enum):
    """Complete state machine for transfer lifecycle"""
    INITIATED = "INITIATED"
    DEBIT_IN_PROGRESS = "DEBIT_IN_PROGRESS"
    DEBIT_COMPLETE = "DEBIT_COMPLETE"
    CREDIT_IN_PROGRESS = "CREDIT_IN_PROGRESS"
    CREDIT_COMPLETE = "CREDIT_COMPLETE"
    SUCCESSFUL = "SUCCESSFUL"
    FAILED = "FAILED"
    ROLLED_BACK = "ROLLED_BACK"
    ROLLBACK_FAILED = "ROLLBACK_FAILED"


class TransferResult(Enum):
    """Transfer outcome"""
    SUCCESS = "success"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"
    ROLLBACK_FAILED = "rollback_failed"


@dataclass
class Transfer:
    """Transfer record (stored in database)"""
    id: Optional[int] = None
    sender_account_id: str = ""
    recipient_account_id: str = ""
    amount: float = 0.0
    currency: str = "USD"
    transaction_id: str = ""
    state: TransferState = TransferState.INITIATED
    initiated_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    retry_count: int = 0
    max_retries: int = 3
    last_error: Optional[str] = None
    locked_until: Optional[datetime] = None
    idempotency_key: str = ""
    
    def to_dict(self) -> dict:
        """Convert to dictionary, handling enum and datetime"""
        d = asdict(self)
        d['state'] = self.state.value
        d['initiated_at'] = self.initiated_at.isoformat() if self.initiated_at else None
        d['completed_at'] = self.completed_at.isoformat() if self.completed_at else None
        d['locked_until'] = self.locked_until.isoformat() if self.locked_until else None
        return d


@dataclass
class AuditLog:
    """
    Immutable audit trail entry for transfer operations
    Every operation (state change, debit, credit, rollback) is logged here
    Enables reconciliation and forensics
    """
    id: Optional[int] = None
    transaction_id: str = ""
    transfer_id: Optional[int] = None
    timestamp: Optional[datetime] = None
    operation: str = ""  # debit, credit, state_change, rollback, etc.
    previous_state: Optional[str] = None
    new_state: Optional[str] = None
    ledger_response: Optional[str] = None  # JSON string
    error_details: Optional[str] = None
    correlation_id: Optional[str] = None
    is_critical: bool = False
    
    def to_dict(self) -> dict:
        """Convert to dictionary"""
        d = asdict(self)
        d['timestamp'] = self.timestamp.isoformat() if self.timestamp else None
        return d


@dataclass
class LedgerOperationResult:
    """Result of a ledger debit/credit operation"""
    success: bool
    transaction_id: str
    message: str
    ledger_reference_id: Optional[str] = None
    new_balance: Optional[float] = None
    timestamp: Optional[datetime] = None
    
    def to_dict(self) -> dict:
        """Convert to dictionary"""
        return {
            "success": self.success,
            "transaction_id": self.transaction_id,
            "message": self.message,
            "ledger_reference_id": self.ledger_reference_id,
            "new_balance": self.new_balance,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
        }


# Exception classes

class TransferException(Exception):
    """Base exception for transfer operations"""
    pass


class LedgerException(TransferException):
    """Generic ledger error"""
    pass


class LedgerTimeoutError(LedgerException):
    """Ledger operation timed out"""
    pass


class LedgerInsufficientFundsError(LedgerException):
    """Insufficient balance in sender account"""
    pass


class InvalidStateError(TransferException):
    """Invalid state transition"""
    pass


class RollbackFailedError(TransferException):
    """Compensating transaction failed; manual intervention needed"""
    pass
