"""
Compensation Service

Handles rollback operations for partial transfer failures.
"""

import asyncio
from datetime import datetime
from typing import Optional
import logging

from src.adapters.ledger_adapter import LedgerAdapter


class CompensationError(Exception):
    """Raised when compensation operation fails."""
    pass


class CompensationService:
    """
    Service for handling compensating transactions (rollbacks).
    
    When a credit fails after debit succeeds, this service reverses
    the debit to maintain consistency.
    """
    
    def __init__(self, ledger_adapter: LedgerAdapter):
        """
        Initialize compensation service.
        
        Args:
            ledger_adapter: Adapter for ledger operations
        """
        self.ledger_adapter = ledger_adapter
        self.logger = logging.getLogger("compensation_service")
    
    async def reverse_debit(
        self,
        transaction_id: str,
        account_number: str,
        amount: float,
        timeout: Optional[float] = 15.0
    ):
        """
        Reverse a debit by crediting the account.
        
        Args:
            transaction_id: Original transaction ID
            account_number: Account that was debited
            amount: Amount to credit back
            timeout: Operation timeout
            
        Raises:
            CompensationError: If reversal fails
        """
        compensation_txn_id = f"{transaction_id}-COMP"
        
        self.logger.warning(
            f"Reversing debit for transaction {transaction_id}",
            extra={
                "original_transaction_id": transaction_id,
                "compensation_transaction_id": compensation_txn_id,
                "account": account_number[-4:],
                "amount": amount
            }
        )
        
        try:
            # Credit back the debited amount
            response = await self.ledger_adapter.post_credit(
                transaction_id=compensation_txn_id,
                account_number=account_number,
                amount=amount,
                timeout=timeout
            )
            
            if response.status.value == "success":
                self.logger.info(
                    f"Compensation successful for {transaction_id}",
                    extra={
                        "original_transaction_id": transaction_id,
                        "compensation_transaction_id": compensation_txn_id,
                        "ledger_entry_id": response.ledger_entry_id
                    }
                )
            else:
                raise CompensationError(
                    f"Compensation failed: {response.message}"
                )
                
        except Exception as e:
            self.logger.error(
                f"CRITICAL: Compensation failed for {transaction_id}",
                extra={
                    "original_transaction_id": transaction_id,
                    "compensation_transaction_id": compensation_txn_id,
                    "error": str(e)
                },
                exc_info=True
            )
            
            # This is critical - manual intervention required
            await self._alert_operations_team(
                transaction_id=transaction_id,
                account_number=account_number,
                amount=amount,
                error=str(e)
            )
            
            raise CompensationError(f"Compensation failed: {e}")
    
    async def _alert_operations_team(
        self,
        transaction_id: str,
        account_number: str,
        amount: float,
        error: str
    ):
        """
        Alert operations team about compensation failure.
        
        In production, this would:
        - Send PagerDuty alert
        - Create JIRA ticket
        - Send email to ops team
        - Add to manual intervention queue
        """
        alert_message = f"""
        CRITICAL: COMPENSATION FAILURE REQUIRES MANUAL INTERVENTION
        
        Transaction ID: {transaction_id}
        Account: {account_number[-4:]}
        Amount: ${amount:.2f}
        Error: {error}
        Timestamp: {datetime.utcnow().isoformat()}
        
        Action Required:
        1. Verify account balance for {account_number}
        2. Manually credit ${amount:.2f} if debit was posted
        3. Update transaction state to ROLLED_BACK
        4. Notify customer service
        """
        
        self.logger.critical(
            "MANUAL INTERVENTION REQUIRED",
            extra={
                "alert_message": alert_message,
                "transaction_id": transaction_id
            }
        )
        
        # In production: Send to alerting system
        # await alerting_system.send_critical_alert(alert_message)
