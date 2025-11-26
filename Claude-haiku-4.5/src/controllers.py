"""
Transfer HTTP controller
Provides API endpoint for transfer initiation
Waits for complete state machine before responding
"""

import logging
from datetime import datetime
from uuid import uuid4
from typing import Dict, Any

from src.models import (
    Transfer,
    TransferState,
    LedgerInsufficientFundsError,
    LedgerTimeoutError,
    LedgerException,
)

logger = logging.getLogger(__name__)


class TransferController:
    """
    HTTP endpoint controller for transfer operations.
    KEY: Does NOT respond until state machine completes (synchronous).
    """
    
    def __init__(self, db_service, state_machine):
        """
        Args:
            db_service: Database service
            state_machine: Transfer state machine orchestrator
        """
        self.db = db_service
        self.state_machine = state_machine
    
    def initiate_transfer(self, request_data: Dict[str, Any]) -> tuple:
        """
        Process transfer initiation request.
        
        Request body:
        {
            "sender_account_id": "ACC-001",
            "recipient_account_id": "ACC-002",
            "amount": 500.00,
            "currency": "USD"
        }
        
        Response (after ledger confirmation):
        Success (200):
        {
            "status": "success",
            "transfer_id": 12345,
            "transaction_id": "TX-2025-11-26-ABC123XYZ",
            "message": "Transfer completed and confirmed in ledger"
        }
        
        Failure (400/503):
        {
            "status": "failed" | "error",
            "transfer_id": 12345,
            "transaction_id": "TX-2025-11-26-ABC123XYZ",
            "error": "Error code",
            "message": "Human-readable message"
        }
        
        Args:
            request_data: JSON request body
            
        Returns:
            Tuple of (response_dict, http_status_code)
        """
        transfer = None
        
        try:
            # ===== Step 1: Validate request =====
            self._validate_transfer_request(request_data)
            
            logger.info(
                f"Transfer initiation request: "
                f"sender={request_data['sender_account_id']}, "
                f"recipient={request_data['recipient_account_id']}, "
                f"amount={request_data['amount']}"
            )
            
            # ===== Step 2: Create transfer record (state=INITIATED) =====
            transaction_id = self._generate_transaction_id()
            
            transfer = Transfer(
                sender_account_id=request_data['sender_account_id'],
                recipient_account_id=request_data['recipient_account_id'],
                amount=request_data['amount'],
                currency=request_data.get('currency', 'USD'),
                transaction_id=transaction_id,
                state=TransferState.INITIATED,
                initiated_at=datetime.utcnow(),
                idempotency_key=self._generate_idempotency_key()
            )
            
            transfer.id = self.db.save_transfer(transfer)
            
            logger.info(
                f"Transfer created: TX-{transaction_id}, "
                f"transfer_id={transfer.id}, state=INITIATED"
            )
            
            # ===== Step 3: Process through state machine (SYNCHRONOUS) =====
            # THIS IS THE KEY FIX: Wait for ledger operations to complete
            logger.info(f"Processing transfer through state machine: TX-{transaction_id}")
            
            result = self.state_machine.process_transfer(transfer.id)
            
            # ===== Step 4: Return response =====
            if result['status'] == 'success':
                logger.info(f"Transfer successful: TX-{transaction_id}")
                return {
                    "status": "success",
                    "transfer_id": transfer.id,
                    "transaction_id": transfer.transaction_id,
                    "message": "Transfer completed and confirmed in ledger"
                }, 200
            else:
                # State machine returned error; return appropriate HTTP status
                status_code = self._determine_status_code(result)
                logger.warning(
                    f"Transfer failed: TX-{transaction_id}, "
                    f"status={result['status']}, error={result.get('error')}"
                )
                return result, status_code
            
        except ValueError as e:
            # Invalid request
            logger.warning(f"Invalid transfer request: {str(e)}")
            return {
                "status": "failed",
                "transfer_id": transfer.id if transfer else None,
                "error": "Invalid request",
                "message": str(e)
            }, 400
        
        except LedgerInsufficientFundsError as e:
            # Insufficient funds
            logger.warning(f"Insufficient funds: {str(e)}")
            return {
                "status": "failed",
                "transfer_id": transfer.id if transfer else None,
                "transaction_id": transfer.transaction_id if transfer else None,
                "error": "Insufficient funds",
                "message": "Transfer rejected; sender account has insufficient balance"
            }, 400
        
        except (LedgerTimeoutError, LedgerException) as e:
            # Ledger service error
            logger.error(f"Ledger error: {str(e)}")
            return {
                "status": "failed",
                "transfer_id": transfer.id if transfer else None,
                "transaction_id": transfer.transaction_id if transfer else None,
                "error": "Ledger service error",
                "message": "Transfer failed; transaction rolled back if partial"
            }, 503
        
        except Exception as e:
            # Unexpected error
            logger.exception(f"Unexpected error: {str(e)}")
            return {
                "status": "error",
                "transfer_id": transfer.id if transfer else None,
                "transaction_id": transfer.transaction_id if transfer else None,
                "message": "Internal server error"
            }, 500
    
    def get_transfer_status(self, transfer_id: int) -> tuple:
        """
        Query transfer status by ID.
        Includes full audit trail from logs.
        
        Args:
            transfer_id: Transfer ID
            
        Returns:
            Tuple of (response_dict, http_status_code)
        """
        try:
            transfer = self.db.get_transfer(transfer_id)
            if not transfer:
                return {"error": "Transfer not found"}, 404
            
            audit_logs = self.db.get_audit_logs(transfer.transaction_id)
            
            return {
                "transfer_id": transfer.id,
                "transaction_id": transfer.transaction_id,
                "state": transfer.state.value,
                "sender_account": transfer.sender_account_id,
                "recipient_account": transfer.recipient_account_id,
                "amount": transfer.amount,
                "currency": transfer.currency,
                "initiated_at": transfer.initiated_at.isoformat() if transfer.initiated_at else None,
                "completed_at": transfer.completed_at.isoformat() if transfer.completed_at else None,
                "retry_count": transfer.retry_count,
                "last_error": transfer.last_error,
                "audit_logs": [log.to_dict() for log in audit_logs]
            }, 200
            
        except Exception as e:
            logger.exception(f"Error querying transfer {transfer_id}: {str(e)}")
            return {"error": "Internal server error"}, 500
    
    def _validate_transfer_request(self, data: Dict[str, Any]):
        """
        Validate transfer request.
        Raises ValueError if invalid.
        """
        required_fields = ['sender_account_id', 'recipient_account_id', 'amount']
        for field in required_fields:
            if field not in data:
                raise ValueError(f"Missing required field: {field}")
        
        if not isinstance(data['amount'], (int, float)):
            raise ValueError("Amount must be numeric")
        
        if data['amount'] <= 0:
            raise ValueError("Amount must be positive")
        
        if len(str(data['amount']).split('.')[-1]) > 2:
            raise ValueError("Amount must have at most 2 decimal places")
        
        if data['sender_account_id'] == data['recipient_account_id']:
            raise ValueError("Sender and recipient must be different")
        
        if not data['sender_account_id'].strip():
            raise ValueError("Sender account ID cannot be empty")
        
        if not data['recipient_account_id'].strip():
            raise ValueError("Recipient account ID cannot be empty")
    
    def _generate_transaction_id(self) -> str:
        """Generate unique transaction ID for tracking"""
        date_str = datetime.utcnow().strftime("%Y-%m-%d")
        random_str = str(uuid4())[:8].upper()
        return f"TX-{date_str}-{random_str}"
    
    def _generate_idempotency_key(self) -> str:
        """Generate idempotency key for duplicate detection"""
        return str(uuid4())
    
    def _determine_status_code(self, result: Dict[str, Any]) -> int:
        """Determine HTTP status code from result"""
        status = result.get('status')
        error = result.get('error', '').lower()
        
        if status == 'error':
            if 'rollback' in error:
                return 500  # Critical error
            return 500
        
        if status == 'failed':
            if 'insufficient' in error:
                return 400  # Bad request
            if 'ledger' in error:
                return 503  # Service unavailable
            return 400
        
        return 500
