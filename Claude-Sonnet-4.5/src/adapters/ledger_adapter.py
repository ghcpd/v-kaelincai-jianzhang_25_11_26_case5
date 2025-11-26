"""
Ledger Service Adapter

Handles communication with core banking ledger system.
Implements retry logic, timeouts, and error handling.
"""

import asyncio
from datetime import datetime
from typing import Optional, Dict
import logging
import uuid

from mocks.mock_ledger_service import (
    MockLedgerService,
    LedgerRequest,
    LedgerResponse,
    LedgerOperationType,
    LedgerResponseStatus
)


class LedgerTimeoutError(Exception):
    """Raised when ledger operation times out."""
    pass


class LedgerServiceError(Exception):
    """Raised when ledger service is unavailable."""
    pass


class LedgerAdapter:
    """
    Adapter for communicating with core banking ledger.
    
    Features:
    - Synchronous confirmation (waits for ledger response)
    - Configurable timeouts
    - Retry with exponential backoff
    - Idempotency support
    - Structured error handling
    """
    
    def __init__(
        self,
        ledger_service: MockLedgerService,
        default_timeout: float = 10.0,
        max_retries: int = 3,
        initial_retry_delay: float = 1.0,
        backoff_multiplier: float = 2.0
    ):
        """
        Initialize ledger adapter.
        
        Args:
            ledger_service: Mock or real ledger service instance
            default_timeout: Default operation timeout in seconds
            max_retries: Maximum retry attempts for retriable errors
            initial_retry_delay: Initial delay before first retry
            backoff_multiplier: Exponential backoff multiplier
        """
        self.ledger_service = ledger_service
        self.default_timeout = default_timeout
        self.max_retries = max_retries
        self.initial_retry_delay = initial_retry_delay
        self.backoff_multiplier = backoff_multiplier
        self.logger = logging.getLogger("ledger_adapter")
    
    async def post_debit(
        self,
        transaction_id: str,
        account_number: str,
        amount: float,
        timeout: Optional[float] = None
    ) -> LedgerResponse:
        """
        Post a debit (withdrawal) to the ledger.
        
        Args:
            transaction_id: Unique transaction ID
            account_number: Account to debit
            amount: Amount to debit
            timeout: Operation timeout (uses default if not specified)
            
        Returns:
            LedgerResponse with operation result
            
        Raises:
            LedgerTimeoutError: Operation timed out
            LedgerServiceError: Service unavailable
        """
        request = LedgerRequest(
            transaction_id=transaction_id,
            operation=LedgerOperationType.DEBIT,
            account_number=account_number,
            amount=amount,
            correlation_id=str(uuid.uuid4()),
            idempotency_key=f"debit-{transaction_id}"
        )
        
        return await self._execute_with_retry(request, timeout)
    
    async def post_credit(
        self,
        transaction_id: str,
        account_number: str,
        amount: float,
        timeout: Optional[float] = None
    ) -> LedgerResponse:
        """
        Post a credit (deposit) to the ledger.
        
        Args:
            transaction_id: Unique transaction ID
            account_number: Account to credit
            amount: Amount to credit
            timeout: Operation timeout (uses default if not specified)
            
        Returns:
            LedgerResponse with operation result
            
        Raises:
            LedgerTimeoutError: Operation timed out
            LedgerServiceError: Service unavailable
        """
        request = LedgerRequest(
            transaction_id=transaction_id,
            operation=LedgerOperationType.CREDIT,
            account_number=account_number,
            amount=amount,
            correlation_id=str(uuid.uuid4()),
            idempotency_key=f"credit-{transaction_id}"
        )
        
        return await self._execute_with_retry(request, timeout)
    
    async def _execute_with_retry(
        self,
        request: LedgerRequest,
        timeout: Optional[float] = None
    ) -> LedgerResponse:
        """
        Execute ledger request with retry logic.
        
        Retries on:
        - Network errors
        - Service unavailable (503)
        - Timeouts (up to max_retries)
        
        Does NOT retry on:
        - Business rule violations (insufficient funds, account locked)
        - Account not found
        - Duplicate transactions
        """
        timeout_seconds = timeout or self.default_timeout
        retry_delay = self.initial_retry_delay
        
        for attempt in range(self.max_retries):
            try:
                self.logger.info(
                    f"Ledger request attempt {attempt + 1}/{self.max_retries}",
                    extra={
                        "transaction_id": request.transaction_id,
                        "operation": request.operation.value,
                        "account": self._mask_account(request.account_number),
                        "amount": request.amount
                    }
                )
                
                # Execute with timeout
                response = await asyncio.wait_for(
                    self.ledger_service.post_transaction(request),
                    timeout=timeout_seconds
                )
                
                # Check if response indicates a retriable error
                if self._is_retriable_error(response):
                    if attempt < self.max_retries - 1:
                        self.logger.warning(
                            f"Retriable error, retrying in {retry_delay}s",
                            extra={
                                "transaction_id": request.transaction_id,
                                "error": response.status.value,
                                "attempt": attempt + 1
                            }
                        )
                        await asyncio.sleep(retry_delay)
                        retry_delay *= self.backoff_multiplier
                        continue
                
                # Log final result
                self._log_response(request, response, attempt + 1)
                return response
                
            except asyncio.TimeoutError:
                if attempt < self.max_retries - 1:
                    self.logger.warning(
                        f"Timeout, retrying in {retry_delay}s",
                        extra={
                            "transaction_id": request.transaction_id,
                            "timeout_seconds": timeout_seconds,
                            "attempt": attempt + 1
                        }
                    )
                    await asyncio.sleep(retry_delay)
                    retry_delay *= self.backoff_multiplier
                else:
                    self.logger.error(
                        "Max retries exceeded, timeout",
                        extra={"transaction_id": request.transaction_id}
                    )
                    raise LedgerTimeoutError(
                        f"Ledger operation timed out after {self.max_retries} attempts"
                    )
        
        # Should not reach here, but handle gracefully
        raise LedgerServiceError("Ledger operation failed after all retries")
    
    def _is_retriable_error(self, response: LedgerResponse) -> bool:
        """Determine if error is retriable."""
        retriable_statuses = {
            LedgerResponseStatus.NETWORK_ERROR,
            LedgerResponseStatus.SERVICE_UNAVAILABLE,
            LedgerResponseStatus.TIMEOUT
        }
        return response.status in retriable_statuses
    
    def _log_response(self, request: LedgerRequest, response: LedgerResponse, attempt: int):
        """Log ledger response with appropriate level."""
        log_data = {
            "transaction_id": request.transaction_id,
            "operation": request.operation.value,
            "account": self._mask_account(request.account_number),
            "amount": request.amount,
            "status": response.status.value,
            "attempt": attempt
        }
        
        if response.status == LedgerResponseStatus.SUCCESS:
            log_data.update({
                "ledger_entry_id": response.ledger_entry_id,
                "posted_at": response.posted_at.isoformat() if response.posted_at else None,
                "new_balance": response.new_balance
            })
            self.logger.info("Ledger operation successful", extra=log_data)
        else:
            log_data.update({
                "error_code": response.error_code,
                "error_message": response.message
            })
            self.logger.error("Ledger operation failed", extra=log_data)
    
    @staticmethod
    def _mask_account(account_number: str) -> str:
        """Mask account number for logging (show only last 4 digits)."""
        if len(account_number) <= 4:
            return "****"
        return "****" + account_number[-4:]
