"""
Ledger adapter - synchronous wrapper for ledger service with timeout and retry
"""

import logging
import time
import concurrent.futures
from typing import Optional
from datetime import datetime
from uuid import uuid4

from src.models import (
    LedgerOperationResult,
    LedgerException,
    LedgerTimeoutError,
    LedgerInsufficientFundsError,
)

logger = logging.getLogger(__name__)


class LedgerAdapter:
    """
    Synchronous wrapper around ledger service.
    - Enforces timeouts
    - Retries with exponential backoff
    - No silent failures (all exceptions propagate)
    - Logs all operations with transaction ID
    """
    
    def __init__(self, ledger_service, max_retries=3, base_timeout_sec=5):
        """
        Args:
            ledger_service: Underlying ledger service (mock or real)
            max_retries: Number of retry attempts
            base_timeout_sec: Timeout for each attempt
        """
        self.ledger_service = ledger_service
        self.max_retries = max_retries
        self.base_timeout_sec = base_timeout_sec
    
    def debit_account(
        self,
        account_id: str,
        amount: float,
        transaction_id: str,
        timeout_sec: Optional[int] = None
    ) -> LedgerOperationResult:
        """
        Synchronously debit sender account with retry logic.
        
        Args:
            account_id: Sender account ID
            amount: Amount to debit
            transaction_id: Unique transaction identifier for tracking
            timeout_sec: Timeout in seconds (default: base_timeout_sec)
            
        Returns:
            LedgerOperationResult with success/failure details
            
        Raises:
            LedgerTimeoutError: Operation timed out after max retries
            LedgerInsufficientFundsError: Insufficient balance
            LedgerException: Other ledger errors
        """
        timeout = timeout_sec or self.base_timeout_sec
        
        for attempt in range(self.max_retries):
            try:
                logger.info(
                    f"Debit attempt {attempt + 1}/{self.max_retries} "
                    f"for TX-{transaction_id}, account={account_id}, amount={amount}"
                )
                
                result = self._call_ledger_with_timeout(
                    operation="debit",
                    account_id=account_id,
                    amount=amount,
                    transaction_id=transaction_id,
                    timeout=timeout
                )
                
                if result.success:
                    logger.info(
                        f"Debit succeeded on attempt {attempt + 1} "
                        f"for TX-{transaction_id}: {result.message}"
                    )
                    return result
                else:
                    # Ledger returned failure (e.g., insufficient funds)
                    if "insufficient" in result.message.lower():
                        logger.warning(
                            f"Insufficient funds for TX-{transaction_id}: {result.message}"
                        )
                        raise LedgerInsufficientFundsError(result.message)
                    else:
                        logger.error(
                            f"Debit failed for TX-{transaction_id}: {result.message}"
                        )
                        raise LedgerException(result.message)
                        
            except concurrent.futures.TimeoutError as e:
                logger.warning(
                    f"Debit timeout on attempt {attempt + 1} for TX-{transaction_id}; "
                    f"timeout={timeout}s"
                )
                if attempt == self.max_retries - 1:
                    # Final attempt exhausted
                    logger.error(
                        f"Debit failed after {self.max_retries} timeout attempts "
                        f"for TX-{transaction_id}"
                    )
                    raise LedgerTimeoutError(
                        f"Debit timeout after {self.max_retries} attempts for TX-{transaction_id}"
                    )
                # Else: retry with exponential backoff
                backoff = 2 ** attempt
                logger.info(f"Retrying after {backoff}s backoff...")
                time.sleep(backoff)
                
            except (LedgerTimeoutError, LedgerInsufficientFundsError):
                # These are expected; propagate immediately
                raise
            except Exception as e:
                logger.error(f"Debit error for TX-{transaction_id}: {str(e)}")
                if attempt == self.max_retries - 1:
                    raise LedgerException(f"Debit failed: {str(e)}")
                time.sleep(2 ** attempt)
        
        # Should not reach here
        raise LedgerException(f"Debit failed after {self.max_retries} attempts")
    
    def credit_account(
        self,
        account_id: str,
        amount: float,
        transaction_id: str,
        timeout_sec: Optional[int] = None
    ) -> LedgerOperationResult:
        """
        Synchronously credit recipient account with retry logic.
        
        Args:
            account_id: Recipient account ID
            amount: Amount to credit
            transaction_id: Unique transaction identifier for tracking
            timeout_sec: Timeout in seconds (default: base_timeout_sec)
            
        Returns:
            LedgerOperationResult with success/failure details
            
        Raises:
            LedgerTimeoutError: Operation timed out after max retries
            LedgerException: Other ledger errors
        """
        timeout = timeout_sec or self.base_timeout_sec
        
        for attempt in range(self.max_retries):
            try:
                logger.info(
                    f"Credit attempt {attempt + 1}/{self.max_retries} "
                    f"for TX-{transaction_id}, account={account_id}, amount={amount}"
                )
                
                result = self._call_ledger_with_timeout(
                    operation="credit",
                    account_id=account_id,
                    amount=amount,
                    transaction_id=transaction_id,
                    timeout=timeout
                )
                
                if result.success:
                    logger.info(
                        f"Credit succeeded on attempt {attempt + 1} "
                        f"for TX-{transaction_id}: {result.message}"
                    )
                    return result
                else:
                    logger.error(
                        f"Credit failed for TX-{transaction_id}: {result.message}"
                    )
                    raise LedgerException(result.message)
                    
            except concurrent.futures.TimeoutError:
                logger.warning(
                    f"Credit timeout on attempt {attempt + 1} for TX-{transaction_id}; "
                    f"timeout={timeout}s"
                )
                if attempt == self.max_retries - 1:
                    logger.error(
                        f"Credit failed after {self.max_retries} timeout attempts "
                        f"for TX-{transaction_id}"
                    )
                    raise LedgerTimeoutError(
                        f"Credit timeout after {self.max_retries} attempts for TX-{transaction_id}"
                    )
                backoff = 2 ** attempt
                logger.info(f"Retrying after {backoff}s backoff...")
                time.sleep(backoff)
                
            except (LedgerTimeoutError, Exception) as e:
                logger.error(f"Credit error for TX-{transaction_id}: {str(e)}")
                if attempt == self.max_retries - 1:
                    raise LedgerException(f"Credit failed: {str(e)}")
                time.sleep(2 ** attempt)
        
        raise LedgerException(f"Credit failed after {self.max_retries} attempts")
    
    def rollback_debit(
        self,
        account_id: str,
        amount: float,
        original_transaction_id: str
    ) -> LedgerOperationResult:
        """
        Compensating transaction: reverse a debit (credit sender back).
        Used when credit operation fails after debit succeeded.
        
        Args:
            account_id: Sender account ID (to be credited back)
            amount: Amount to reverse
            original_transaction_id: Original TX-ID (for linking)
            
        Returns:
            LedgerOperationResult
            
        Raises:
            LedgerException: Rollback failed (critical; manual intervention needed)
        """
        rollback_tx_id = f"{original_transaction_id}-ROLLBACK-{uuid4().hex[:8]}"
        
        logger.warning(
            f"Initiating rollback for TX-{original_transaction_id}; "
            f"rollback_tx_id={rollback_tx_id}"
        )
        
        try:
            result = self._call_ledger_with_timeout(
                operation="rollback_credit",
                account_id=account_id,
                amount=amount,
                transaction_id=rollback_tx_id,
                timeout=self.base_timeout_sec
            )
            
            if result.success:
                logger.info(
                    f"Rollback succeeded for TX-{original_transaction_id}: {result.message}"
                )
                return result
            else:
                logger.critical(
                    f"Rollback failed for TX-{original_transaction_id}: {result.message}"
                )
                raise LedgerException(f"Rollback failed: {result.message}")
                
        except Exception as e:
            logger.critical(
                f"Rollback error for TX-{original_transaction_id}: {str(e)}. "
                f"Manual intervention required."
            )
            raise LedgerException(f"Rollback critical failure: {str(e)}")
    
    def _call_ledger_with_timeout(
        self,
        operation: str,
        account_id: str,
        amount: float,
        transaction_id: str,
        timeout: int
    ) -> LedgerOperationResult:
        """
        Execute ledger operation with timeout protection.
        
        Args:
            operation: Operation type (debit, credit, rollback_credit)
            account_id: Account ID
            amount: Amount
            transaction_id: Transaction ID
            timeout: Timeout in seconds
            
        Returns:
            LedgerOperationResult
            
        Raises:
            concurrent.futures.TimeoutError: If timeout exceeded
        """
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(
                self.ledger_service.execute_operation,
                operation=operation,
                account_id=account_id,
                amount=amount,
                transaction_id=transaction_id
            )
            try:
                result = future.result(timeout=timeout)
                return result
            except concurrent.futures.TimeoutError:
                future.cancel()
                raise
