"""
Transfer Controller

Orchestrates transfer operations with confirmed acknowledgment pattern.
"""

import asyncio
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Optional
import logging
import uuid

from src.models.transaction_state_machine import (
    TransactionStateMachine,
    TransactionState,
    StateTransitionEvent,
    InvalidTransitionError
)
from src.adapters.ledger_adapter import (
    LedgerAdapter,
    LedgerTimeoutError,
    LedgerServiceError
)
from src.services.compensation_service import CompensationService
from src.logging.audit_logger import AuditLogger
from mocks.mock_ledger_service import LedgerResponseStatus


@dataclass
class TransferRequest:
    """Transfer request from API layer."""
    from_account: str
    to_account: str
    amount: float
    currency: str = "USD"
    reference: Optional[str] = None


@dataclass
class TransferResponse:
    """Transfer response to API layer."""
    transaction_id: str
    status: str  # "completed", "failed", "processing"
    message: str
    current_state: str
    ledger_confirmation: Optional[Dict] = None
    error: Optional[Dict] = None
    timeline: Optional[list] = None


class TransferValidationError(Exception):
    """Raised when transfer request validation fails."""
    pass


class TransferController:
    """
    Transfer orchestration controller with confirmed acknowledgment.
    
    KEY FIX: Does NOT return success until ledger confirms both debit AND credit.
    """
    
    MIN_AMOUNT = 0.01
    MAX_AMOUNT = 10000.00
    
    def __init__(
        self,
        ledger_adapter: LedgerAdapter,
        compensation_service: CompensationService,
        audit_logger: AuditLogger
    ):
        """
        Initialize transfer controller.
        
        Args:
            ledger_adapter: Adapter for ledger communication
            compensation_service: Service for handling rollbacks
            audit_logger: Structured audit logger
        """
        self.ledger_adapter = ledger_adapter
        self.compensation_service = compensation_service
        self.audit_logger = audit_logger
        self.logger = logging.getLogger("transfer_controller")
    
    async def execute_transfer(self, request: TransferRequest) -> TransferResponse:
        """
        Execute a transfer with confirmed acknowledgment.
        
        This is the main entry point that FIXES the "false success" bug.
        It waits for ledger confirmation before returning success.
        
        Args:
            request: Transfer request details
            
        Returns:
            TransferResponse with actual outcome (not premature success)
        """
        # Generate unique transaction ID
        transaction_id = f"TXN-{uuid.uuid4().hex[:12].upper()}"
        
        # Initialize state machine
        state_machine = TransactionStateMachine(
            transaction_id=transaction_id,
            initial_state=TransactionState.INITIATED
        )
        
        # Log transfer initiation
        self.audit_logger.log_transfer_initiated(
            transaction_id=transaction_id,
            from_account=request.from_account,
            to_account=request.to_account,
            amount=request.amount,
            currency=request.currency
        )
        
        try:
            # Step 1: Validate transfer request
            await self._validate_transfer(request, state_machine)
            
            # Step 2: Process transfer (await ledger confirmation)
            await self._process_transfer(request, state_machine)
            
            # Step 3: Mark as success ONLY if both debit and credit confirmed
            state_machine.transition(
                to_state=TransactionState.SUCCESS,
                event=StateTransitionEvent.CREDIT_CONFIRMED,
                metadata={"completion_time": datetime.utcnow().isoformat()}
            )
            
            self.audit_logger.log_transfer_completed(
                transaction_id=transaction_id,
                final_state=TransactionState.SUCCESS.value
            )
            
            return TransferResponse(
                transaction_id=transaction_id,
                status="completed",
                message="Transfer completed successfully",
                current_state=state_machine.current_state.value,
                ledger_confirmation={
                    "debit_posted": True,
                    "credit_posted": True,
                    "timestamp": datetime.utcnow().isoformat()
                },
                timeline=state_machine.get_timeline()
            )
            
        except TransferValidationError as e:
            # Validation failure - no ledger operations attempted
            self.audit_logger.log_transfer_failed(
                transaction_id=transaction_id,
                error_type="validation_error",
                error_message=str(e)
            )
            
            return TransferResponse(
                transaction_id=transaction_id,
                status="failed",
                message=str(e),
                current_state=state_machine.current_state.value,
                error={
                    "code": "VALIDATION_ERROR",
                    "details": str(e)
                },
                timeline=state_machine.get_timeline()
            )
            
        except LedgerTimeoutError:
            # Timeout - transaction may be processing
            self.audit_logger.log_transfer_timeout(
                transaction_id=transaction_id,
                current_state=state_machine.current_state.value
            )
            
            return TransferResponse(
                transaction_id=transaction_id,
                status="processing",
                message="Transfer is being processed. Check status endpoint for updates.",
                current_state=state_machine.current_state.value,
                error={
                    "code": "TIMEOUT",
                    "details": "Ledger operation timed out, status uncertain"
                },
                timeline=state_machine.get_timeline()
            )
            
        except Exception as e:
            # Unexpected error - attempt compensation if needed
            await self._handle_failure(state_machine, str(e))
            
            self.audit_logger.log_transfer_failed(
                transaction_id=transaction_id,
                error_type=type(e).__name__,
                error_message=str(e)
            )
            
            return TransferResponse(
                transaction_id=transaction_id,
                status="failed",
                message=f"Transfer failed: {str(e)}",
                current_state=state_machine.current_state.value,
                error={
                    "code": "TRANSFER_FAILED",
                    "details": str(e)
                },
                timeline=state_machine.get_timeline()
            )
    
    async def _validate_transfer(
        self,
        request: TransferRequest,
        state_machine: TransactionStateMachine
    ):
        """Validate transfer request."""
        state_machine.transition(
            to_state=TransactionState.VALIDATING,
            event=StateTransitionEvent.VALIDATION_STARTED
        )
        
        # Validate amount
        if request.amount < self.MIN_AMOUNT:
            state_machine.transition(
                to_state=TransactionState.VALIDATION_FAILED,
                event=StateTransitionEvent.VALIDATION_REJECTED,
                metadata={"reason": "amount_too_small"}
            )
            raise TransferValidationError(
                f"Amount too small: ${request.amount:.2f} (minimum: ${self.MIN_AMOUNT:.2f})"
            )
        
        if request.amount > self.MAX_AMOUNT:
            state_machine.transition(
                to_state=TransactionState.VALIDATION_FAILED,
                event=StateTransitionEvent.VALIDATION_REJECTED,
                metadata={"reason": "amount_exceeds_limit"}
            )
            raise TransferValidationError(
                f"Amount exceeds limit: ${request.amount:.2f} (maximum: ${self.MAX_AMOUNT:.2f})"
            )
        
        # Validate accounts are different
        if request.from_account == request.to_account:
            state_machine.transition(
                to_state=TransactionState.VALIDATION_FAILED,
                event=StateTransitionEvent.VALIDATION_REJECTED,
                metadata={"reason": "same_account"}
            )
            raise TransferValidationError("Cannot transfer to the same account")
        
        # Validation passed
        state_machine.transition(
            to_state=TransactionState.PROCESSING,
            event=StateTransitionEvent.VALIDATION_PASSED
        )
    
    async def _process_transfer(
        self,
        request: TransferRequest,
        state_machine: TransactionStateMachine
    ):
        """
        Process transfer by posting to ledger.
        
        KEY FIX: This method AWAITS ledger confirmation before returning.
        """
        # Step 1: Debit sender account
        state_machine.transition(
            to_state=TransactionState.LEDGER_DEBIT,
            event=StateTransitionEvent.DEBIT_INITIATED
        )
        
        self.logger.info(
            f"Initiating debit for transaction {state_machine.transaction_id}",
            extra={
                "transaction_id": state_machine.transaction_id,
                "from_account": request.from_account[-4:],
                "amount": request.amount
            }
        )
        
        # WAIT FOR DEBIT CONFIRMATION (not fire-and-forget!)
        debit_response = await self.ledger_adapter.post_debit(
            transaction_id=state_machine.transaction_id,
            account_number=request.from_account,
            amount=request.amount
        )
        
        # Check debit result
        if debit_response.status != LedgerResponseStatus.SUCCESS:
            state_machine.transition(
                to_state=TransactionState.DEBIT_FAILED,
                event=StateTransitionEvent.DEBIT_REJECTED,
                metadata={
                    "error_code": debit_response.error_code,
                    "error_message": debit_response.message
                }
            )
            raise Exception(f"Debit failed: {debit_response.message}")
        
        # Debit confirmed - log it
        self.audit_logger.log_debit_posted(
            transaction_id=state_machine.transaction_id,
            account=request.from_account,
            amount=request.amount,
            ledger_entry_id=debit_response.ledger_entry_id
        )
        
        # Step 2: Credit recipient account
        state_machine.transition(
            to_state=TransactionState.LEDGER_CREDIT,
            event=StateTransitionEvent.CREDIT_INITIATED
        )
        
        self.logger.info(
            f"Initiating credit for transaction {state_machine.transaction_id}",
            extra={
                "transaction_id": state_machine.transaction_id,
                "to_account": request.to_account[-4:],
                "amount": request.amount
            }
        )
        
        try:
            # WAIT FOR CREDIT CONFIRMATION
            credit_response = await self.ledger_adapter.post_credit(
                transaction_id=state_machine.transaction_id,
                account_number=request.to_account,
                amount=request.amount
            )
            
            # Check credit result
            if credit_response.status != LedgerResponseStatus.SUCCESS:
                # Credit failed after debit succeeded - need compensation!
                state_machine.transition(
                    to_state=TransactionState.CREDIT_FAILED,
                    event=StateTransitionEvent.CREDIT_REJECTED,
                    metadata={
                        "error_code": credit_response.error_code,
                        "error_message": credit_response.message
                    }
                )
                
                # Attempt to reverse the debit
                await self._compensate_failed_credit(request, state_machine)
                
                raise Exception(f"Credit failed: {credit_response.message}")
            
            # Credit confirmed - log it
            self.audit_logger.log_credit_posted(
                transaction_id=state_machine.transaction_id,
                account=request.to_account,
                amount=request.amount,
                ledger_entry_id=credit_response.ledger_entry_id
            )
            
        except Exception as e:
            # Credit operation failed - compensate
            if state_machine.current_state == TransactionState.LEDGER_CREDIT:
                state_machine.transition(
                    to_state=TransactionState.CREDIT_FAILED,
                    event=StateTransitionEvent.CREDIT_REJECTED,
                    metadata={"error": str(e)}
                )
                await self._compensate_failed_credit(request, state_machine)
            raise
    
    async def _compensate_failed_credit(
        self,
        request: TransferRequest,
        state_machine: TransactionStateMachine
    ):
        """Compensate for failed credit by reversing debit."""
        state_machine.transition(
            to_state=TransactionState.COMPENSATING,
            event=StateTransitionEvent.COMPENSATION_STARTED
        )
        
        self.logger.warning(
            f"Compensating failed credit for transaction {state_machine.transaction_id}",
            extra={"transaction_id": state_machine.transaction_id}
        )
        
        # Use compensation service to reverse debit
        await self.compensation_service.reverse_debit(
            transaction_id=state_machine.transaction_id,
            account_number=request.from_account,
            amount=request.amount
        )
        
        state_machine.transition(
            to_state=TransactionState.ROLLED_BACK,
            event=StateTransitionEvent.COMPENSATION_COMPLETED
        )
        
        self.audit_logger.log_transfer_rolled_back(
            transaction_id=state_machine.transaction_id,
            reason="credit_failed_after_debit"
        )
    
    async def _handle_failure(self, state_machine: TransactionStateMachine, error_message: str):
        """Handle unexpected failure."""
        # Determine appropriate failure state based on current state
        if state_machine.current_state in [TransactionState.INITIATED, TransactionState.VALIDATING]:
            # No ledger operations attempted
            pass
        elif state_machine.current_state == TransactionState.PROCESSING:
            try:
                state_machine.transition(
                    to_state=TransactionState.PROCESSING_FAILED,
                    event=StateTransitionEvent.PROCESSING_ERROR,
                    metadata={"error": error_message}
                )
            except InvalidTransitionError:
                pass
