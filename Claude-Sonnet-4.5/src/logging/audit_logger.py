"""
Audit Logger

Structured logging for transfer operations with transaction correlation.
"""

import json
import logging
from datetime import datetime
from typing import Optional, Dict, Any
import uuid


class AuditLogger:
    """
    Structured audit logger for transfer operations.
    
    Features:
    - Unique transaction identifiers in all logs
    - Sensitive data masking (account numbers)
    - Machine-readable JSON output
    - Correlation IDs for distributed tracing
    """
    
    def __init__(self, logger_name: str = "audit"):
        """
        Initialize audit logger.
        
        Args:
            logger_name: Name of the logger instance
        """
        self.logger = logging.getLogger(logger_name)
    
    def log_transfer_initiated(
        self,
        transaction_id: str,
        from_account: str,
        to_account: str,
        amount: float,
        currency: str = "USD",
        correlation_id: Optional[str] = None
    ):
        """Log transfer initiation."""
        self._log_event(
            event_type="transfer_initiated",
            transaction_id=transaction_id,
            data={
                "from_account": self._mask_account(from_account),
                "to_account": self._mask_account(to_account),
                "amount": amount,
                "currency": currency,
                "correlation_id": correlation_id or str(uuid.uuid4())
            }
        )
    
    def log_debit_posted(
        self,
        transaction_id: str,
        account: str,
        amount: float,
        ledger_entry_id: Optional[str] = None
    ):
        """Log successful debit posting."""
        self._log_event(
            event_type="debit_posted",
            transaction_id=transaction_id,
            data={
                "account": self._mask_account(account),
                "amount": amount,
                "ledger_entry_id": ledger_entry_id
            }
        )
    
    def log_credit_posted(
        self,
        transaction_id: str,
        account: str,
        amount: float,
        ledger_entry_id: Optional[str] = None
    ):
        """Log successful credit posting."""
        self._log_event(
            event_type="credit_posted",
            transaction_id=transaction_id,
            data={
                "account": self._mask_account(account),
                "amount": amount,
                "ledger_entry_id": ledger_entry_id
            }
        )
    
    def log_transfer_completed(
        self,
        transaction_id: str,
        final_state: str
    ):
        """Log transfer completion."""
        self._log_event(
            event_type="transfer_completed",
            transaction_id=transaction_id,
            data={
                "final_state": final_state
            },
            level=logging.INFO
        )
    
    def log_transfer_failed(
        self,
        transaction_id: str,
        error_type: str,
        error_message: str
    ):
        """Log transfer failure."""
        self._log_event(
            event_type="transfer_failed",
            transaction_id=transaction_id,
            data={
                "error_type": error_type,
                "error_message": error_message
            },
            level=logging.ERROR
        )
    
    def log_transfer_timeout(
        self,
        transaction_id: str,
        current_state: str
    ):
        """Log transfer timeout."""
        self._log_event(
            event_type="transfer_timeout",
            transaction_id=transaction_id,
            data={
                "current_state": current_state,
                "status": "uncertain"
            },
            level=logging.WARNING
        )
    
    def log_transfer_rolled_back(
        self,
        transaction_id: str,
        reason: str
    ):
        """Log transfer rollback."""
        self._log_event(
            event_type="transfer_rolled_back",
            transaction_id=transaction_id,
            data={
                "reason": reason
            },
            level=logging.WARNING
        )
    
    def _log_event(
        self,
        event_type: str,
        transaction_id: str,
        data: Dict[str, Any],
        level: int = logging.INFO
    ):
        """
        Log a structured audit event.
        
        Args:
            event_type: Type of event (e.g., "transfer_initiated")
            transaction_id: Unique transaction identifier
            data: Event-specific data
            level: Log level
        """
        log_entry = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "event_type": event_type,
            "transaction_id": transaction_id,
            **data
        }
        
        # Log as JSON for structured parsing
        self.logger.log(
            level,
            json.dumps(log_entry),
            extra={"transaction_id": transaction_id}
        )
    
    @staticmethod
    def _mask_account(account_number: str) -> str:
        """
        Mask account number for security.
        
        Shows only last 4 digits: ****6789
        """
        if len(account_number) <= 4:
            return "****"
        return "****" + account_number[-4:]
