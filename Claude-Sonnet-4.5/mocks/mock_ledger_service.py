"""
Mock Ledger Service for Transfer Module Testing

This mock simulates the core banking ledger system with configurable
failure scenarios for comprehensive integration testing.
"""

import asyncio
import random
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Dict, Optional
import uuid


class LedgerOperationType(Enum):
    DEBIT = "debit"
    CREDIT = "credit"


class LedgerResponseStatus(Enum):
    SUCCESS = "success"
    INSUFFICIENT_FUNDS = "insufficient_funds"
    ACCOUNT_NOT_FOUND = "account_not_found"
    ACCOUNT_LOCKED = "account_locked"
    TIMEOUT = "timeout"
    NETWORK_ERROR = "network_error"
    SERVICE_UNAVAILABLE = "service_unavailable"
    DUPLICATE_TRANSACTION = "duplicate_transaction"


@dataclass
class Account:
    account_number: str
    balance: float
    is_locked: bool = False
    daily_debit_total: float = 0.0


@dataclass
class LedgerRequest:
    transaction_id: str
    operation: LedgerOperationType
    account_number: str
    amount: float
    correlation_id: Optional[str] = None
    idempotency_key: Optional[str] = None


@dataclass
class LedgerResponse:
    transaction_id: str
    status: LedgerResponseStatus
    message: str
    posted_at: Optional[datetime] = None
    new_balance: Optional[float] = None
    ledger_entry_id: Optional[str] = None
    error_code: Optional[str] = None
    error_details: Optional[Dict] = None


class MockLedgerService:
    """
    Simulated core banking ledger with configurable failure scenarios.
    
    Features:
    - Account balance tracking
    - Transaction history
    - Configurable delays (network latency)
    - Failure injection (timeouts, insufficient funds, etc.)
    - Idempotency support
    - Duplicate detection
    """
    
    def __init__(
        self,
        base_delay_ms: int = 100,
        timeout_probability: float = 0.0,
        network_error_probability: float = 0.0,
        service_unavailable_probability: float = 0.0
    ):
        """
        Initialize mock ledger service.
        
        Args:
            base_delay_ms: Base processing delay in milliseconds
            timeout_probability: Probability of timeout (0.0-1.0)
            network_error_probability: Probability of network error (0.0-1.0)
            service_unavailable_probability: Probability of 503 error (0.0-1.0)
        """
        self.accounts: Dict[str, Account] = {}
        self.transaction_history: Dict[str, LedgerResponse] = {}
        self.base_delay_ms = base_delay_ms
        self.timeout_probability = timeout_probability
        self.network_error_probability = network_error_probability
        self.service_unavailable_probability = service_unavailable_probability
        self.processed_idempotency_keys = set()
        
        # Statistics
        self.total_requests = 0
        self.successful_operations = 0
        self.failed_operations = 0
        
    def create_account(
        self,
        account_number: str,
        initial_balance: float = 1000.0,
        is_locked: bool = False
    ) -> Account:
        """Create a test account."""
        account = Account(
            account_number=account_number,
            balance=initial_balance,
            is_locked=is_locked
        )
        self.accounts[account_number] = account
        return account
    
    def get_account(self, account_number: str) -> Optional[Account]:
        """Retrieve account by number."""
        return self.accounts.get(account_number)
    
    def reset(self):
        """Reset all accounts and transaction history."""
        self.accounts.clear()
        self.transaction_history.clear()
        self.processed_idempotency_keys.clear()
        self.total_requests = 0
        self.successful_operations = 0
        self.failed_operations = 0
    
    async def post_transaction(self, request: LedgerRequest) -> LedgerResponse:
        """
        Process a ledger transaction (debit or credit).
        
        This is the main entry point that simulates real ledger behavior,
        including delays, failures, and business rule validation.
        """
        self.total_requests += 1
        
        # Simulate network latency
        delay_seconds = self.base_delay_ms / 1000.0
        await asyncio.sleep(delay_seconds)
        
        # Check for idempotency (prevent duplicate processing)
        if request.idempotency_key and request.idempotency_key in self.processed_idempotency_keys:
            # Return the original response
            if request.transaction_id in self.transaction_history:
                return self.transaction_history[request.transaction_id]
            return LedgerResponse(
                transaction_id=request.transaction_id,
                status=LedgerResponseStatus.DUPLICATE_TRANSACTION,
                message="Transaction already processed",
                error_code="DUPLICATE_TXN"
            )
        
        # Inject random failures based on configuration
        if random.random() < self.timeout_probability:
            # Simulate timeout - sleep longer than expected
            await asyncio.sleep(10.0)
            self.failed_operations += 1
            return LedgerResponse(
                transaction_id=request.transaction_id,
                status=LedgerResponseStatus.TIMEOUT,
                message="Ledger service timeout",
                error_code="TIMEOUT"
            )
        
        if random.random() < self.network_error_probability:
            self.failed_operations += 1
            return LedgerResponse(
                transaction_id=request.transaction_id,
                status=LedgerResponseStatus.NETWORK_ERROR,
                message="Network error communicating with ledger",
                error_code="NETWORK_ERROR"
            )
        
        if random.random() < self.service_unavailable_probability:
            self.failed_operations += 1
            return LedgerResponse(
                transaction_id=request.transaction_id,
                status=LedgerResponseStatus.SERVICE_UNAVAILABLE,
                message="Ledger service temporarily unavailable",
                error_code="SERVICE_UNAVAILABLE_503"
            )
        
        # Validate account exists
        account = self.accounts.get(request.account_number)
        if not account:
            self.failed_operations += 1
            return LedgerResponse(
                transaction_id=request.transaction_id,
                status=LedgerResponseStatus.ACCOUNT_NOT_FOUND,
                message=f"Account {request.account_number} not found",
                error_code="ACCOUNT_NOT_FOUND"
            )
        
        # Check if account is locked
        if account.is_locked:
            self.failed_operations += 1
            return LedgerResponse(
                transaction_id=request.transaction_id,
                status=LedgerResponseStatus.ACCOUNT_LOCKED,
                message=f"Account {request.account_number} is locked",
                error_code="ACCOUNT_LOCKED"
            )
        
        # Process based on operation type
        if request.operation == LedgerOperationType.DEBIT:
            return await self._process_debit(request, account)
        elif request.operation == LedgerOperationType.CREDIT:
            return await self._process_credit(request, account)
        else:
            self.failed_operations += 1
            return LedgerResponse(
                transaction_id=request.transaction_id,
                status=LedgerResponseStatus.NETWORK_ERROR,
                message=f"Unknown operation type: {request.operation}",
                error_code="INVALID_OPERATION"
            )
    
    async def _process_debit(self, request: LedgerRequest, account: Account) -> LedgerResponse:
        """Process a debit (withdrawal) operation."""
        # Check sufficient funds
        if account.balance < request.amount:
            self.failed_operations += 1
            return LedgerResponse(
                transaction_id=request.transaction_id,
                status=LedgerResponseStatus.INSUFFICIENT_FUNDS,
                message=f"Insufficient funds. Balance: ${account.balance:.2f}, Requested: ${request.amount:.2f}",
                error_code="INSUFFICIENT_FUNDS",
                error_details={
                    "current_balance": account.balance,
                    "requested_amount": request.amount,
                    "shortfall": request.amount - account.balance
                }
            )
        
        # Perform debit
        account.balance -= request.amount
        account.daily_debit_total += request.amount
        
        # Record idempotency key
        if request.idempotency_key:
            self.processed_idempotency_keys.add(request.idempotency_key)
        
        self.successful_operations += 1
        
        response = LedgerResponse(
            transaction_id=request.transaction_id,
            status=LedgerResponseStatus.SUCCESS,
            message=f"Debit successful: ${request.amount:.2f}",
            posted_at=datetime.utcnow(),
            new_balance=account.balance,
            ledger_entry_id=f"LED-{uuid.uuid4().hex[:8].upper()}"
        )
        
        self.transaction_history[request.transaction_id] = response
        return response
    
    async def _process_credit(self, request: LedgerRequest, account: Account) -> LedgerResponse:
        """Process a credit (deposit) operation."""
        # Perform credit
        account.balance += request.amount
        
        # Record idempotency key
        if request.idempotency_key:
            self.processed_idempotency_keys.add(request.idempotency_key)
        
        self.successful_operations += 1
        
        response = LedgerResponse(
            transaction_id=request.transaction_id,
            status=LedgerResponseStatus.SUCCESS,
            message=f"Credit successful: ${request.amount:.2f}",
            posted_at=datetime.utcnow(),
            new_balance=account.balance,
            ledger_entry_id=f"LED-{uuid.uuid4().hex[:8].upper()}"
        )
        
        self.transaction_history[request.transaction_id] = response
        return response
    
    def get_statistics(self) -> Dict:
        """Get service statistics."""
        success_rate = (
            (self.successful_operations / self.total_requests * 100)
            if self.total_requests > 0
            else 0.0
        )
        
        return {
            "total_requests": self.total_requests,
            "successful_operations": self.successful_operations,
            "failed_operations": self.failed_operations,
            "success_rate_percent": round(success_rate, 2),
            "total_accounts": len(self.accounts),
            "total_balance": sum(acc.balance for acc in self.accounts.values())
        }


# Preset configurations for common test scenarios

def create_reliable_ledger() -> MockLedgerService:
    """Create a reliable ledger with no failures."""
    return MockLedgerService(
        base_delay_ms=100,
        timeout_probability=0.0,
        network_error_probability=0.0,
        service_unavailable_probability=0.0
    )


def create_flaky_ledger() -> MockLedgerService:
    """Create a flaky ledger with occasional timeouts."""
    return MockLedgerService(
        base_delay_ms=200,
        timeout_probability=0.1,  # 10% timeout rate
        network_error_probability=0.05,  # 5% network errors
        service_unavailable_probability=0.0
    )


def create_degraded_ledger() -> MockLedgerService:
    """Create a degraded ledger with high failure rate."""
    return MockLedgerService(
        base_delay_ms=500,
        timeout_probability=0.3,  # 30% timeout rate
        network_error_probability=0.2,  # 20% network errors
        service_unavailable_probability=0.1  # 10% service unavailable
    )


def create_slow_ledger() -> MockLedgerService:
    """Create a slow but reliable ledger."""
    return MockLedgerService(
        base_delay_ms=2000,  # 2 second delay
        timeout_probability=0.0,
        network_error_probability=0.0,
        service_unavailable_probability=0.0
    )


# Example usage
if __name__ == "__main__":
    async def demo():
        # Create ledger service
        ledger = create_reliable_ledger()
        
        # Create test accounts
        sender = ledger.create_account("1234567890", initial_balance=1000.0)
        recipient = ledger.create_account("0987654321", initial_balance=500.0)
        
        print("Initial balances:")
        print(f"  Sender: ${sender.balance:.2f}")
        print(f"  Recipient: ${recipient.balance:.2f}")
        
        # Simulate transfer: debit sender
        debit_request = LedgerRequest(
            transaction_id="TXN-001",
            operation=LedgerOperationType.DEBIT,
            account_number="1234567890",
            amount=250.0,
            idempotency_key="debit-001"
        )
        
        debit_response = await ledger.post_transaction(debit_request)
        print(f"\nDebit result: {debit_response.status.value}")
        print(f"  Message: {debit_response.message}")
        print(f"  New balance: ${debit_response.new_balance:.2f}")
        
        # Credit recipient
        credit_request = LedgerRequest(
            transaction_id="TXN-001",
            operation=LedgerOperationType.CREDIT,
            account_number="0987654321",
            amount=250.0,
            idempotency_key="credit-001"
        )
        
        credit_response = await ledger.post_transaction(credit_request)
        print(f"\nCredit result: {credit_response.status.value}")
        print(f"  Message: {credit_response.message}")
        print(f"  New balance: ${credit_response.new_balance:.2f}")
        
        print("\n" + "="*50)
        print("Statistics:")
        stats = ledger.get_statistics()
        for key, value in stats.items():
            print(f"  {key}: {value}")
    
    asyncio.run(demo())
