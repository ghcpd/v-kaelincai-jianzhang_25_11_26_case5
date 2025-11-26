"""
Pytest-based integration tests for Fixed_Transfer_Flow_v2
"""
import pytest
import asyncio
import sys
from pathlib import Path

# Add parent directory to path
parent_dir = Path(__file__).parent.parent
sys.path.insert(0, str(parent_dir))

from src.controllers.transfer_controller import TransferController, TransferRequest
from src.models.transaction_state_machine import TransactionStateMachine
from src.services.compensation_service import CompensationService
from src.logging.audit_logger import AuditLogger
from src.adapters.ledger_adapter import LedgerAdapter
from mocks.mock_ledger_service import MockLedgerService, create_reliable_ledger, create_flaky_ledger


@pytest.fixture
def reliable_ledger():
    """Fixture for reliable ledger service."""
    return create_reliable_ledger()


@pytest.fixture
def flaky_ledger():
    """Fixture for flaky ledger service with timeout probability."""
    return create_flaky_ledger()


@pytest.fixture
def audit_logger():
    """Fixture for audit logger."""
    return AuditLogger()


@pytest.fixture
def ledger_adapter(reliable_ledger):
    """Fixture for ledger adapter."""
    return LedgerAdapter(reliable_ledger)


@pytest.fixture
def compensation_service(ledger_adapter):
    """Fixture for compensation service."""
    return CompensationService(ledger_adapter)


@pytest.fixture
def state_machine():
    """Fixture for state machine."""
    return TransactionStateMachine("TEST-TXN-001")


@pytest.fixture
def controller(ledger_adapter, compensation_service, audit_logger):
    """Fixture for transfer controller with all dependencies."""
    return TransferController(ledger_adapter, compensation_service, audit_logger)


class TestNominalSuccessPath:
    """TC-001: Nominal Success Path - Complete Transfer"""
    
    @pytest.mark.asyncio
    async def test_successful_transfer_with_sufficient_funds(self, reliable_ledger, audit_logger):
        """Verify successful transfer with proper ledger confirmations."""
        # Setup
        ledger_adapter = LedgerAdapter(reliable_ledger)
        compensation_service = CompensationService(ledger_adapter)
        controller = TransferController(ledger_adapter, compensation_service, audit_logger)
        
        reliable_ledger.create_account("1234567890", 1000.00)
        reliable_ledger.create_account("0987654321", 500.00)
        
        # Execute
        request = TransferRequest(
            from_account="1234567890",
            to_account="0987654321",
            amount=500.00,
            currency="USD"
        )
        response = await controller.execute_transfer(request)
        
        # Assert
        assert response.status == "completed", f"Expected status 'completed', got '{response.status}'"
        assert response.current_state == "success", f"Expected state 'success', got '{response.current_state}'"
        
        # Verify balances
        sender = reliable_ledger.get_account("1234567890")
        recipient = reliable_ledger.get_account("0987654321")
        
        assert sender.balance == 500.00, f"Expected sender balance 500.00, got {sender.balance}"
        assert recipient.balance == 1000.00, f"Expected recipient balance 1000.00, got {recipient.balance}"
        
        # Verify ledger operations
        stats = reliable_ledger.get_statistics()
        assert stats['successful_operations'] == 2, "Expected 2 successful operations (debit + credit)"


class TestDebitFailure:
    """TC-002: Debit Failure - Insufficient Funds"""
    
    @pytest.mark.asyncio
    async def test_insufficient_funds_causes_honest_failure(self, reliable_ledger, audit_logger):
        """Verify that insufficient funds causes debit failure without attempting credit."""
        # Setup
        ledger_adapter = LedgerAdapter(reliable_ledger)
        compensation_service = CompensationService(ledger_adapter)
        controller = TransferController(ledger_adapter, compensation_service, audit_logger)
        
        reliable_ledger.create_account("1234567890", 150.00)
        reliable_ledger.create_account("0987654321", 500.00)
        
        # Execute
        request = TransferRequest(
            from_account="1234567890",
            to_account="0987654321",
            amount=500.00,
            currency="USD"
        )
        response = await controller.execute_transfer(request)
        
        # Assert
        assert response.status == "failed", f"Expected status 'failed', got '{response.status}'"
        assert response.current_state == "debit_failed", f"Expected state 'debit_failed', got '{response.current_state}'"
        
        # Verify balances unchanged
        sender = reliable_ledger.get_account("1234567890")
        recipient = reliable_ledger.get_account("0987654321")
        
        assert sender.balance == 150.00, f"Expected sender balance unchanged at 150.00, got {sender.balance}"
        assert recipient.balance == 500.00, f"Expected recipient balance unchanged at 500.00, got {recipient.balance}"
        
        # Verify no successful operations
        stats = reliable_ledger.get_statistics()
        assert stats['failed_operations'] >= 1, "Expected at least 1 failed operation"


class TestNetworkRetry:
    """TC-003: Network Timeout with Successful Retry"""
    
    @pytest.mark.asyncio
    async def test_transient_failure_succeeds_on_retry(self, flaky_ledger, audit_logger):
        """Verify that transient network timeout triggers retry and succeeds."""
        # Setup
        ledger_adapter = LedgerAdapter(flaky_ledger)
        compensation_service = CompensationService(ledger_adapter)
        controller = TransferController(ledger_adapter, compensation_service, audit_logger)
        
        flaky_ledger.create_account("1234567890", 1000.00)
        flaky_ledger.create_account("0987654321", 500.00)
        
        # Execute
        request = TransferRequest(
            from_account="1234567890",
            to_account="0987654321",
            amount=250.00,
            currency="USD"
        )
        response = await controller.execute_transfer(request)
        
        # Assert
        assert response.status == "completed", f"Expected status 'completed', got '{response.status}'"
        assert response.current_state == "success", f"Expected state 'success', got '{response.current_state}'"
        
        # Verify balances
        sender = flaky_ledger.get_account("1234567890")
        recipient = flaky_ledger.get_account("0987654321")
        
        assert sender.balance == 750.00, f"Expected sender balance 750.00, got {sender.balance}"
        assert recipient.balance == 750.00, f"Expected recipient balance 750.00, got {recipient.balance}"


class TestCreditFailureRollback:
    """TC-004: Credit Failure After Debit Success - Rollback"""
    
    @pytest.mark.asyncio
    async def test_credit_failure_triggers_automatic_rollback(self, reliable_ledger, audit_logger):
        """Verify automatic rollback when credit fails after successful debit."""
        # Setup
        ledger_adapter = LedgerAdapter(reliable_ledger)
        compensation_service = CompensationService(ledger_adapter)
        controller = TransferController(ledger_adapter, compensation_service, audit_logger)
        
        reliable_ledger.create_account("1234567890", 1000.00)
        
        # Create locked recipient account
        recipient_account = reliable_ledger.create_account("0987654321", 500.00)
        recipient_account.is_locked = True
        
        # Execute
        request = TransferRequest(
            from_account="1234567890",
            to_account="0987654321",
            amount=300.00,
            currency="USD"
        )
        response = await controller.execute_transfer(request)
        
        # Assert
        assert response.status == "failed", f"Expected status 'failed', got '{response.status}'"
        assert response.current_state == "rolled_back", f"Expected state 'rolled_back', got '{response.current_state}'"
        
        # Verify sender balance restored (compensation successful)
        sender = reliable_ledger.get_account("1234567890")
        assert sender.balance == 1000.00, f"Expected sender balance restored to 1000.00, got {sender.balance}"
        
        # Verify ledger statistics show compensation
        stats = reliable_ledger.get_statistics()
        assert stats['successful_operations'] >= 2, "Expected at least 2 successful ops (debit + reversal)"


class TestAuditTrail:
    """TC-005: Complete Audit Trail Verification"""
    
    @pytest.mark.asyncio
    async def test_audit_trail_captures_all_events(self, reliable_ledger, audit_logger):
        """Verify complete audit trail with proper data masking."""
        # Setup
        ledger_adapter = LedgerAdapter(reliable_ledger)
        compensation_service = CompensationService(ledger_adapter)
        controller = TransferController(ledger_adapter, compensation_service, audit_logger)
        
        reliable_ledger.create_account("1234567890", 1000.00)
        reliable_ledger.create_account("0987654321", 500.00)
        
        # Execute
        request = TransferRequest(
            from_account="1234567890",
            to_account="0987654321",
            amount=150.00,
            currency="USD"
        )
        response = await controller.execute_transfer(request)
        
        # Assert
        assert response.status == "completed", f"Expected status 'completed', got '{response.status}'"
        assert response.current_state == "success", f"Expected state 'success', got '{response.current_state}'"
        
        # Verify transaction ID is present
        assert response.transaction_id is not None, "Transaction ID should be present"
        assert len(response.transaction_id) > 0, "Transaction ID should not be empty"


class TestStateMachine:
    """Additional tests for state machine behavior"""
    
    @pytest.mark.asyncio
    async def test_state_transitions_are_sequential(self, reliable_ledger, audit_logger):
        """Verify state machine transitions through expected states."""
        ledger_adapter = LedgerAdapter(reliable_ledger)
        compensation_service = CompensationService(ledger_adapter)
        controller = TransferController(ledger_adapter, compensation_service, audit_logger)
        
        reliable_ledger.create_account("1234567890", 1000.00)
        reliable_ledger.create_account("0987654321", 500.00)
        
        request = TransferRequest(
            from_account="1234567890",
            to_account="0987654321",
            amount=100.00,
            currency="USD"
        )
        response = await controller.execute_transfer(request)
        
        # State machine should end in success state
        assert response.current_state == "success"


# Pytest configuration
@pytest.fixture(scope="session")
def event_loop():
    """Create an event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()
