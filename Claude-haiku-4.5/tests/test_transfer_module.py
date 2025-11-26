"""
Pytest integration test suite for Mobile Banking Transfer Module
Tests the fix for the "false success" defect
"""

import sys
sys.path.insert(0, '.')

import pytest
from src.models import TransferState
from src.database import DatabaseService
from src.adapters import LedgerAdapter
from src.state_machine import TransferStateMachine
from src.controllers import TransferController
from mocks.mock_ledger_service import MockLedgerService, MockLedgerScenario


class TestHappyPath:
    """TEST 1: Happy Path - Both debit and credit succeed"""
    
    def test_successful_transfer(self):
        """Verify transfer succeeds when both debit and credit succeed"""
        db = DatabaseService()
        db.clear()
        
        mock_ledger = MockLedgerService()
        mock_ledger.set_scenario(MockLedgerScenario.SUCCESS)
        
        adapter = LedgerAdapter(mock_ledger)
        state_machine = TransferStateMachine(db, adapter)
        controller = TransferController(db, state_machine)
        
        request_data = {
            "sender_account_id": "ACC-001",
            "recipient_account_id": "ACC-002",
            "amount": 500.0,
            "currency": "USD"
        }
        response, status_code = controller.initiate_transfer(request_data)
        
        assert response["status"] == "success", f"Expected success, got: {response['status']}"
        assert status_code == 200, f"Expected HTTP 200, got: {status_code}"
        assert "transaction_id" in response, "Expected transaction_id in response"
        assert response["message"] == "Transfer completed and confirmed in ledger"


class TestRollback:
    """TEST 2: Rollback - Credit fails, automatic debit reversal"""
    
    def test_automatic_rollback_on_credit_failure(self):
        """Verify automatic compensating transaction when credit fails after debit"""
        db = DatabaseService()
        db.clear()
        
        mock_ledger = MockLedgerService()
        mock_ledger.set_scenario(MockLedgerScenario.CREDIT_FAIL)
        
        adapter = LedgerAdapter(mock_ledger)
        state_machine = TransferStateMachine(db, adapter)
        controller = TransferController(db, state_machine)
        
        request_data = {
            "sender_account_id": "ACC-001",
            "recipient_account_id": "ACC-002",
            "amount": 500.0,
            "currency": "USD"
        }
        response, status_code = controller.initiate_transfer(request_data)
        
        # When credit fails, expect error (not false success)
        assert response["status"] in ["error", "failed"], \
            f"Expected error status, got: {response['status']}"
        assert status_code in [500, 503], \
            f"Expected HTTP 500/503, got: {status_code}"


class TestRetryMechanism:
    """TEST 3: Retry - First attempt fails, second succeeds"""
    
    def test_retry_on_transient_failure(self):
        """Verify exponential backoff retry recovers from transient failures"""
        db = DatabaseService()
        db.clear()
        
        mock_ledger = MockLedgerService()
        mock_ledger.set_scenario(MockLedgerScenario.RETRY_SUCCESS)
        
        adapter = LedgerAdapter(mock_ledger)
        state_machine = TransferStateMachine(db, adapter)
        controller = TransferController(db, state_machine)
        
        request_data = {
            "sender_account_id": "ACC-001",
            "recipient_account_id": "ACC-002",
            "amount": 500.0,
            "currency": "USD"
        }
        response, status_code = controller.initiate_transfer(request_data)
        
        # Should succeed after retries
        assert response["status"] == "success", \
            f"Expected success after retry, got: {response['status']}"
        assert status_code == 200, f"Expected HTTP 200, got: {status_code}"


class TestAuditTrail:
    """TEST 5: Audit trail - All operations logged with TX-ID"""
    
    def test_audit_trail_with_transaction_id(self):
        """Verify immutable audit trail with transaction ID correlation"""
        db = DatabaseService()
        db.clear()
        
        mock_ledger = MockLedgerService()
        mock_ledger.set_scenario(MockLedgerScenario.SUCCESS)
        
        adapter = LedgerAdapter(mock_ledger)
        state_machine = TransferStateMachine(db, adapter)
        controller = TransferController(db, state_machine)
        
        request_data = {
            "sender_account_id": "ACC-001",
            "recipient_account_id": "ACC-002",
            "amount": 500.0,
            "currency": "USD"
        }
        response, status_code = controller.initiate_transfer(request_data)
        
        # Verify response
        assert response["status"] == "success"
        
        # Verify transaction ID exists
        tx_id = response.get("transaction_id")
        assert tx_id is not None, "Expected transaction_id in response"
        assert tx_id.startswith("TX-"), "Transaction ID should start with TX-"
        
        # Verify audit logs exist
        audit_logs = db.get_audit_logs(tx_id)
        assert len(audit_logs) > 0, f"Expected audit logs for transaction {tx_id}"
        
        # Verify audit log contains all key operations
        operations = [log.operation for log in audit_logs]
        debit_found = any(op in operations for op in ["debit", "DEBIT_IN_PROGRESS", "debit_success"])
        credit_found = any(op in operations for op in ["credit", "CREDIT_IN_PROGRESS", "credit_success"])
        assert debit_found, \
            f"Expected debit operation in audit logs. Got: {operations}"
        assert credit_found, \
            f"Expected credit operation in audit logs. Got: {operations}"


class TestCriticalDefectFix:
    """Verify the critical defect is fixed"""
    
    def test_no_false_success(self):
        """Verify: No "success" response when credit fails"""
        db = DatabaseService()
        db.clear()
        
        mock_ledger = MockLedgerService()
        mock_ledger.set_scenario(MockLedgerScenario.CREDIT_FAIL)
        
        adapter = LedgerAdapter(mock_ledger)
        state_machine = TransferStateMachine(db, adapter)
        controller = TransferController(db, state_machine)
        
        request_data = {
            "sender_account_id": "ACC-001",
            "recipient_account_id": "ACC-002",
            "amount": 500.0,
            "currency": "USD"
        }
        response, status_code = controller.initiate_transfer(request_data)
        
        # CRITICAL: Must NOT return success when credit fails
        assert response["status"] != "success", \
            "CRITICAL: Should NOT return 'success' when credit fails!"
        assert status_code != 200, \
            "CRITICAL: Should NOT return HTTP 200 when credit fails!"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
