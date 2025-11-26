"""
Database service layer - in-memory implementation for testing
Can be replaced with SQLAlchemy/PostgreSQL in production
"""

import logging
from typing import List, Optional
from datetime import datetime

from src.models import Transfer, AuditLog, TransferState

logger = logging.getLogger(__name__)


class DatabaseService:
    """
    In-memory database for testing.
    Production: Replace with SQLAlchemy ORM + PostgreSQL
    """
    
    def __init__(self):
        """Initialize in-memory stores"""
        self.transfers = {}  # transfer_id -> Transfer
        self.audit_logs = []  # List of AuditLog
        self.transfer_counter = 0
    
    def save_transfer(self, transfer: Transfer) -> int:
        """
        Save or update transfer.
        Returns transfer ID.
        """
        if transfer.id is None:
            self.transfer_counter += 1
            transfer.id = self.transfer_counter
        
        self.transfers[transfer.id] = transfer
        
        logger.debug(
            f"Transfer saved: id={transfer.id}, tx_id={transfer.transaction_id}, "
            f"state={transfer.state.value}"
        )
        
        return transfer.id
    
    def get_transfer(self, transfer_id: int) -> Optional[Transfer]:
        """Get transfer by ID"""
        return self.transfers.get(transfer_id)
    
    def get_transfer_by_transaction_id(self, transaction_id: str) -> Optional[Transfer]:
        """Get transfer by transaction ID"""
        for transfer in self.transfers.values():
            if transfer.transaction_id == transaction_id:
                return transfer
        return None
    
    def save_audit_log(self, log: AuditLog):
        """Save audit log entry"""
        if log.id is None:
            log.id = len(self.audit_logs) + 1
        
        self.audit_logs.append(log)
        
        logger.debug(
            f"Audit log saved: tx_id={log.transaction_id}, "
            f"operation={log.operation}"
        )
    
    def get_audit_logs(self, transaction_id: str) -> List[AuditLog]:
        """Get all audit logs for a transaction"""
        return [log for log in self.audit_logs 
                if log.transaction_id == transaction_id]
    
    def get_all_transfers(self) -> List[Transfer]:
        """Get all transfers"""
        return list(self.transfers.values())
    
    def clear(self):
        """Clear all data (for testing)"""
        self.transfers.clear()
        self.audit_logs.clear()
        self.transfer_counter = 0
