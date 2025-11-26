"""
Transfer state machine orchestration
Handles complete transfer lifecycle with state transitions,
ledger operations, and automatic rollback on failure
"""

import logging
from datetime import datetime
from typing import Dict, Any, Optional

from src.models import (
    Transfer,
    TransferState,
    AuditLog,
    LedgerOperationResult,
    InvalidStateError,
    LedgerException,
    LedgerTimeoutError,
    LedgerInsufficientFundsError,
    RollbackFailedError,
)
from src.adapters import LedgerAdapter

logger = logging.getLogger(__name__)


class TransferStateMachine:
    """
    Orchestrates transfer through complete lifecycle.
    Key invariant: Transfer marked SUCCESSFUL only after BOTH
    debit AND credit are confirmed in ledger.
    """
    
    def __init__(self, db_service, ledger_adapter: LedgerAdapter):
        """
        Args:
            db_service: Database service for persistence
            ledger_adapter: Synchronous ledger adapter
        """
        self.db = db_service
        self.ledger_adapter = ledger_adapter
    
    def process_transfer(self, transfer_id: int) -> Dict[str, Any]:
        """
        Main orchestration function.
        Processes transfer through complete state machine.
        
        Args:
            transfer_id: ID of transfer to process
            
        Returns:
            Dict with status, transfer_id, transaction_id, message
            
        Raises:
            Exceptions are caught, logged, and returned as error response
        """
        transfer = None
        try:
            # Load transfer from database
            transfer = self.db.get_transfer(transfer_id)
            if not transfer:
                raise ValueError(f"Transfer {transfer_id} not found")
            
            logger.info(
                f"Starting transfer processing for TX-{transfer.transaction_id}; "
                f"state={transfer.state.value}"
            )
            
            # Validate current state
            if transfer.state != TransferState.INITIATED:
                raise InvalidStateError(
                    f"Cannot process transfer; current state={transfer.state.value}, "
                    f"expected={TransferState.INITIATED.value}"
                )
            
            # ===== PHASE 1: Debit Sender =====
            try:
                transfer.state = TransferState.DEBIT_IN_PROGRESS
                self._audit_log(
                    transfer,
                    operation="state_change",
                    prev_state=TransferState.INITIATED.value,
                    new_state=TransferState.DEBIT_IN_PROGRESS.value
                )
                self.db.save_transfer(transfer)
                
                logger.info(
                    f"Attempting debit for TX-{transfer.transaction_id}; "
                    f"account={transfer.sender_account_id}, amount={transfer.amount}"
                )
                
                debit_result = self.ledger_adapter.debit_account(
                    account_id=transfer.sender_account_id,
                    amount=transfer.amount,
                    transaction_id=transfer.transaction_id,
                    timeout_sec=5
                )
                
                transfer.state = TransferState.DEBIT_COMPLETE
                self._audit_log(
                    transfer,
                    operation="debit_success",
                    prev_state=TransferState.DEBIT_IN_PROGRESS.value,
                    new_state=TransferState.DEBIT_COMPLETE.value,
                    ledger_response=debit_result.to_dict()
                )
                self.db.save_transfer(transfer)
                
                logger.info(
                    f"Debit completed for TX-{transfer.transaction_id}; "
                    f"new_balance={debit_result.new_balance}"
                )
                
            except LedgerInsufficientFundsError as e:
                transfer.state = TransferState.FAILED
                transfer.last_error = str(e)
                self._audit_log(
                    transfer,
                    operation="debit_failed",
                    prev_state=TransferState.DEBIT_IN_PROGRESS.value,
                    new_state=TransferState.FAILED.value,
                    error_details=str(e)
                )
                self.db.save_transfer(transfer)
                
                logger.warning(
                    f"Debit failed for TX-{transfer.transaction_id}: {str(e)}"
                )
                raise
            
            except (LedgerTimeoutError, LedgerException) as e:
                transfer.state = TransferState.FAILED
                transfer.last_error = str(e)
                transfer.retry_count += 1
                self._audit_log(
                    transfer,
                    operation="debit_failed",
                    prev_state=TransferState.DEBIT_IN_PROGRESS.value,
                    new_state=TransferState.FAILED.value,
                    error_details=str(e)
                )
                self.db.save_transfer(transfer)
                
                logger.error(
                    f"Debit error for TX-{transfer.transaction_id}: {str(e)}"
                )
                raise
            
            # ===== PHASE 2: Credit Recipient =====
            try:
                transfer.state = TransferState.CREDIT_IN_PROGRESS
                self._audit_log(
                    transfer,
                    operation="state_change",
                    prev_state=TransferState.DEBIT_COMPLETE.value,
                    new_state=TransferState.CREDIT_IN_PROGRESS.value
                )
                self.db.save_transfer(transfer)
                
                logger.info(
                    f"Attempting credit for TX-{transfer.transaction_id}; "
                    f"account={transfer.recipient_account_id}, amount={transfer.amount}"
                )
                
                credit_result = self.ledger_adapter.credit_account(
                    account_id=transfer.recipient_account_id,
                    amount=transfer.amount,
                    transaction_id=transfer.transaction_id,
                    timeout_sec=5
                )
                
                transfer.state = TransferState.CREDIT_COMPLETE
                self._audit_log(
                    transfer,
                    operation="credit_success",
                    prev_state=TransferState.CREDIT_IN_PROGRESS.value,
                    new_state=TransferState.CREDIT_COMPLETE.value,
                    ledger_response=credit_result.to_dict()
                )
                self.db.save_transfer(transfer)
                
                logger.info(
                    f"Credit completed for TX-{transfer.transaction_id}; "
                    f"new_balance={credit_result.new_balance}"
                )
                
            except (LedgerTimeoutError, LedgerException) as e:
                # ===== CRITICAL: Credit failed; must rollback debit =====
                logger.error(
                    f"Credit failed for TX-{transfer.transaction_id}; initiating rollback: {str(e)}"
                )
                
                transfer.state = TransferState.CREDIT_IN_PROGRESS
                self._audit_log(
                    transfer,
                    operation="credit_failed",
                    prev_state=TransferState.CREDIT_IN_PROGRESS.value,
                    new_state=None,
                    error_details=str(e)
                )
                self.db.save_transfer(transfer)
                
                # Attempt rollback
                try:
                    logger.warning(
                        f"Attempting compensating transaction (rollback) for TX-{transfer.transaction_id}"
                    )
                    
                    rollback_result = self.ledger_adapter.rollback_debit(
                        account_id=transfer.sender_account_id,
                        amount=transfer.amount,
                        original_transaction_id=transfer.transaction_id
                    )
                    
                    transfer.state = TransferState.ROLLED_BACK
                    self._audit_log(
                        transfer,
                        operation="rollback_success",
                        prev_state=TransferState.CREDIT_IN_PROGRESS.value,
                        new_state=TransferState.ROLLED_BACK.value,
                        ledger_response=rollback_result.to_dict()
                    )
                    self.db.save_transfer(transfer)
                    
                    logger.info(
                        f"Rollback succeeded for TX-{transfer.transaction_id}; "
                        f"state={TransferState.ROLLED_BACK.value}"
                    )
                    
                    # Raise original credit error
                    raise
                    
                except Exception as rollback_err:
                    # Rollback failed! Critical state.
                    transfer.state = TransferState.ROLLBACK_FAILED
                    transfer.last_error = f"Rollback failed: {str(rollback_err)}"
                    
                    self._audit_log(
                        transfer,
                        operation="rollback_failed",
                        prev_state=TransferState.CREDIT_IN_PROGRESS.value,
                        new_state=TransferState.ROLLBACK_FAILED.value,
                        error_details=str(rollback_err),
                        is_critical=True
                    )
                    self.db.save_transfer(transfer)
                    
                    logger.critical(
                        f"ROLLBACK FAILED for TX-{transfer.transaction_id}; "
                        f"manual intervention required. Error: {str(rollback_err)}"
                    )
                    
                    # Alert operations team
                    self._alert_operations(
                        transfer,
                        f"Rollback failed for TX-{transfer.transaction_id}; "
                        f"sender debited but recipient not credited. Manual review required."
                    )
                    
                    raise RollbackFailedError(
                        f"Critical: Rollback failed for TX-{transfer.transaction_id}. "
                        f"Manual intervention required. Error: {str(rollback_err)}"
                    )
            
            # ===== PHASE 3: Mark Successful =====
            # Only reached if BOTH debit and credit succeeded
            transfer.state = TransferState.SUCCESSFUL
            transfer.completed_at = datetime.utcnow()
            
            self._audit_log(
                transfer,
                operation="transfer_successful",
                prev_state=TransferState.CREDIT_COMPLETE.value,
                new_state=TransferState.SUCCESSFUL.value
            )
            self.db.save_transfer(transfer)
            
            logger.info(
                f"Transfer completed successfully for TX-{transfer.transaction_id}; "
                f"sender={transfer.sender_account_id}, recipient={transfer.recipient_account_id}, "
                f"amount={transfer.amount} {transfer.currency}"
            )
            
            return {
                "status": "success",
                "transfer_id": transfer.id,
                "transaction_id": transfer.transaction_id,
                "message": "Transfer completed and confirmed in ledger"
            }
            
        except LedgerInsufficientFundsError as e:
            logger.warning(f"Transfer rejected: {str(e)}")
            return {
                "status": "failed",
                "transfer_id": transfer.id if transfer else None,
                "transaction_id": transfer.transaction_id if transfer else None,
                "error": "Insufficient funds",
                "message": "Transfer rejected; sender account has insufficient balance"
            }
            
        except (LedgerTimeoutError, LedgerException) as e:
            logger.error(f"Transfer failed due to ledger error: {str(e)}")
            return {
                "status": "failed",
                "transfer_id": transfer.id if transfer else None,
                "transaction_id": transfer.transaction_id if transfer else None,
                "error": "Ledger service error",
                "message": "Transfer failed; transaction rolled back if partial",
                "details": str(e)
            }
            
        except RollbackFailedError as e:
            logger.critical(f"Rollback failed: {str(e)}")
            return {
                "status": "error",
                "transfer_id": transfer.id if transfer else None,
                "transaction_id": transfer.transaction_id if transfer else None,
                "error": "Rollback failure",
                "message": "Critical: Partial transfer; sender debited but recipient not credited. Manual intervention required.",
                "details": str(e)
            }
            
        except Exception as e:
            logger.exception(f"Unexpected error processing transfer: {str(e)}")
            return {
                "status": "error",
                "transfer_id": transfer.id if transfer else None,
                "transaction_id": transfer.transaction_id if transfer else None,
                "message": "Internal server error",
                "details": str(e)
            }
    
    def _audit_log(
        self,
        transfer: Transfer,
        operation: str,
        prev_state: Optional[str] = None,
        new_state: Optional[str] = None,
        ledger_response: Optional[Dict] = None,
        error_details: Optional[str] = None,
        is_critical: bool = False
    ):
        """
        Log operation to immutable audit trail.
        
        Args:
            transfer: Transfer record
            operation: Operation type
            prev_state: Previous state
            new_state: New state
            ledger_response: Ledger response dict
            error_details: Error message
            is_critical: Whether this is a critical issue
        """
        import json
        
        audit = AuditLog(
            transaction_id=transfer.transaction_id,
            transfer_id=transfer.id,
            timestamp=datetime.utcnow(),
            operation=operation,
            previous_state=prev_state,
            new_state=new_state,
            ledger_response=json.dumps(ledger_response) if ledger_response else None,
            error_details=error_details,
            is_critical=is_critical
        )
        
        self.db.save_audit_log(audit)
        
        if is_critical:
            logger.critical(
                f"CRITICAL AUDIT: TX-{transfer.transaction_id}, "
                f"operation={operation}, error={error_details}"
            )
    
    def _alert_operations(self, transfer: Transfer, message: str):
        """
        Alert operations team of critical issue.
        In production, would send Slack/PagerDuty/email.
        """
        logger.critical(
            f"ALERT OPERATIONS: {message} "
            f"[TX-{transfer.transaction_id}, transfer_id={transfer.id}]"
        )
        # TODO: Send to monitoring/alerting system
