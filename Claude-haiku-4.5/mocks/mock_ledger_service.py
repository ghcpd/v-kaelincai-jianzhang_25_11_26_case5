"""
Mock Ledger Service
Simulates core banking ledger for testing without live system
Supports: normal operations, failures, timeouts, retries
"""

import logging
import time
from datetime import datetime
from enum import Enum
from typing import Dict, Optional

from src.models import LedgerOperationResult

logger = logging.getLogger(__name__)


class MockLedgerScenario(Enum):
    """Test scenarios for mock ledger"""
    SUCCESS = "success"  # All operations succeed
    CREDIT_FAIL = "credit_fail"  # Credit fails (tests rollback)
    TIMEOUT = "timeout"  # Operations timeout
    RETRY_SUCCESS = "retry_success"  # First attempt fails, retry succeeds
    INSUFFICIENT_FUNDS = "insufficient_funds"  # Sender has insufficient balance


class MockLedgerService:
    """
    Simulated core banking ledger.
    Used for integration testing without live system access.
    """
    
    def __init__(self):
        """Initialize mock ledger with test accounts"""
        self.accounts = {
            "ACC-001": 10000.0,  # Sender account
            "ACC-002": 5000.0,   # Recipient account
            "ACC-LOW": 100.0,    # Low balance account
        }
        self.operation_history = []  # Track all operations
        self.scenario = MockLedgerScenario.SUCCESS
        self.call_count = {}  # Track call attempts per transaction
    
    def execute_operation(
        self,
        operation: str,
        account_id: str,
        amount: float,
        transaction_id: str
    ) -> LedgerOperationResult:
        """
        Execute simulated ledger operation.
        
        Args:
            operation: "debit", "credit", or "rollback_credit"
            account_id: Account ID
            amount: Amount to transfer
            transaction_id: Transaction ID for tracking
            
        Returns:
            LedgerOperationResult with success/failure details
        """
        # Track call attempts
        call_key = f"{transaction_id}-{operation}"
        self.call_count[call_key] = self.call_count.get(call_key, 0) + 1
        attempt = self.call_count[call_key]
        
        logger.info(
            f"Mock ledger operation: {operation}, "
            f"account={account_id}, amount={amount}, "
            f"tx={transaction_id}, attempt={attempt}, scenario={self.scenario.value}"
        )
        
        # ===== Scenario: Timeout (first attempt) =====
        if self.scenario == MockLedgerScenario.TIMEOUT and attempt == 1:
            logger.warning(
                f"Mock ledger: Simulating timeout for {operation} on {transaction_id}"
            )
            time.sleep(10)  # Simulate hanging
            raise TimeoutError(f"Mock ledger timeout for {operation}")
        
        # ===== Scenario: Retry Success =====
        if self.scenario == MockLedgerScenario.RETRY_SUCCESS:
            if attempt == 1:
                logger.warning(
                    f"Mock ledger: Simulating failure on attempt 1 for {operation}"
                )
                raise ConnectionError(f"Mock ledger connection failed (attempt 1)")
            # Succeed on retry
        
        # ===== Scenario: Credit Fails (for rollback testing) =====
        if (self.scenario == MockLedgerScenario.CREDIT_FAIL and 
            operation == "credit"):
            logger.error(
                f"Mock ledger: Simulating credit failure for {transaction_id}"
            )
            return LedgerOperationResult(
                success=False,
                transaction_id=transaction_id,
                message="Recipient account not found",
                ledger_reference_id=None,
                new_balance=None,
                timestamp=datetime.utcnow()
            )
        
        # ===== Scenario: Insufficient Funds =====
        if (self.scenario == MockLedgerScenario.INSUFFICIENT_FUNDS and
            operation == "debit" and account_id == "ACC-LOW"):
            logger.warning(
                f"Mock ledger: Insufficient funds for {transaction_id}"
            )
            return LedgerOperationResult(
                success=False,
                transaction_id=transaction_id,
                message="Insufficient funds in account",
                ledger_reference_id=None,
                new_balance=self.accounts.get(account_id, 0),
                timestamp=datetime.utcnow()
            )
        
        # ===== Normal operations =====
        if operation == "debit":
            return self._execute_debit(account_id, amount, transaction_id)
        elif operation == "credit":
            return self._execute_credit(account_id, amount, transaction_id)
        elif operation == "rollback_credit":
            return self._execute_rollback_credit(account_id, amount, transaction_id)
        else:
            return LedgerOperationResult(
                success=False,
                transaction_id=transaction_id,
                message=f"Unknown operation: {operation}",
                timestamp=datetime.utcnow()
            )
    
    def _execute_debit(self, account_id: str, amount: float, 
                       transaction_id: str) -> LedgerOperationResult:
        """Execute debit (reduce sender balance)"""
        if account_id not in self.accounts:
            logger.error(f"Account not found: {account_id}")
            return LedgerOperationResult(
                success=False,
                transaction_id=transaction_id,
                message=f"Account {account_id} not found",
                timestamp=datetime.utcnow()
            )
        
        current_balance = self.accounts[account_id]
        if current_balance < amount:
            logger.warning(
                f"Insufficient funds: account={account_id}, "
                f"current={current_balance}, requested={amount}"
            )
            return LedgerOperationResult(
                success=False,
                transaction_id=transaction_id,
                message="Insufficient funds in account",
                new_balance=current_balance,
                ledger_reference_id=None,
                timestamp=datetime.utcnow()
            )
        
        new_balance = current_balance - amount
        self.accounts[account_id] = new_balance
        
        self.operation_history.append({
            "timestamp": datetime.utcnow().isoformat(),
            "operation": "debit",
            "account_id": account_id,
            "amount": amount,
            "new_balance": new_balance,
            "transaction_id": transaction_id
        })
        
        logger.info(
            f"Debit successful: account={account_id}, "
            f"amount={amount}, new_balance={new_balance}"
        )
        
        return LedgerOperationResult(
            success=True,
            transaction_id=transaction_id,
            message=f"Debited {amount} from {account_id}",
            ledger_reference_id=f"LDG-{transaction_id}-DEBIT",
            new_balance=new_balance,
            timestamp=datetime.utcnow()
        )
    
    def _execute_credit(self, account_id: str, amount: float,
                        transaction_id: str) -> LedgerOperationResult:
        """Execute credit (increase recipient balance)"""
        if account_id not in self.accounts:
            logger.error(f"Account not found: {account_id}")
            return LedgerOperationResult(
                success=False,
                transaction_id=transaction_id,
                message=f"Account {account_id} not found",
                timestamp=datetime.utcnow()
            )
        
        new_balance = self.accounts[account_id] + amount
        self.accounts[account_id] = new_balance
        
        self.operation_history.append({
            "timestamp": datetime.utcnow().isoformat(),
            "operation": "credit",
            "account_id": account_id,
            "amount": amount,
            "new_balance": new_balance,
            "transaction_id": transaction_id
        })
        
        logger.info(
            f"Credit successful: account={account_id}, "
            f"amount={amount}, new_balance={new_balance}"
        )
        
        return LedgerOperationResult(
            success=True,
            transaction_id=transaction_id,
            message=f"Credited {amount} to {account_id}",
            ledger_reference_id=f"LDG-{transaction_id}-CREDIT",
            new_balance=new_balance,
            timestamp=datetime.utcnow()
        )
    
    def _execute_rollback_credit(self, account_id: str, amount: float,
                                 transaction_id: str) -> LedgerOperationResult:
        """Execute rollback (reverse a debit by crediting back)"""
        if account_id not in self.accounts:
            logger.error(f"Account not found for rollback: {account_id}")
            return LedgerOperationResult(
                success=False,
                transaction_id=transaction_id,
                message=f"Account {account_id} not found",
                timestamp=datetime.utcnow()
            )
        
        new_balance = self.accounts[account_id] + amount
        self.accounts[account_id] = new_balance
        
        self.operation_history.append({
            "timestamp": datetime.utcnow().isoformat(),
            "operation": "rollback_credit",
            "account_id": account_id,
            "amount": amount,
            "new_balance": new_balance,
            "original_transaction_id": transaction_id
        })
        
        logger.info(
            f"Rollback successful: account={account_id}, "
            f"amount={amount}, new_balance={new_balance}"
        )
        
        return LedgerOperationResult(
            success=True,
            transaction_id=transaction_id,
            message=f"Rolled back {amount} to {account_id}",
            ledger_reference_id=f"LDG-{transaction_id}-ROLLBACK",
            new_balance=new_balance,
            timestamp=datetime.utcnow()
        )
    
    def get_balance(self, account_id: str) -> Optional[float]:
        """Get current account balance"""
        return self.accounts.get(account_id)
    
    def get_operation_history(self) -> list:
        """Get history of all operations"""
        return self.operation_history.copy()
    
    def set_scenario(self, scenario: MockLedgerScenario):
        """Set test scenario"""
        self.scenario = scenario
        logger.info(f"Mock ledger scenario: {scenario.value}")
    
    def reset(self):
        """Reset to initial state"""
        self.accounts = {
            "ACC-001": 10000.0,
            "ACC-002": 5000.0,
            "ACC-LOW": 100.0,
        }
        self.operation_history.clear()
        self.call_count.clear()
        self.scenario = MockLedgerScenario.SUCCESS
        logger.info("Mock ledger reset to initial state")
