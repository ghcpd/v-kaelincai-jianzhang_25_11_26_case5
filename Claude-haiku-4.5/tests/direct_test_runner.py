"""
Direct integration test runner - bypasses YAML encoding issues
Executes five test cases directly without YAML file dependency
"""

import sys
import logging
import json
import time
from datetime import datetime
from typing import Dict, List, Any

from src.models import TransferState
from src.database import DatabaseService
from src.adapters import LedgerAdapter
from src.state_machine import TransferStateMachine
from src.controllers import TransferController
from mocks.mock_ledger_service import MockLedgerService, MockLedgerScenario

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class TestResult:
    """Single test result"""
    def __init__(self, test_case_id, title):
        self.test_case_id = test_case_id
        self.title = title
        self.passed = False
        self.failed = False
        self.error_message = None
        self.start_time = None
        self.end_time = None
        self.details = {}
    
    def duration(self):
        return self.end_time - self.start_time if self.end_time and self.start_time else 0


class DirectIntegrationTestRunner:
    """Runs integration test suite without YAML dependency"""
    
    def __init__(self):
        self.results = []
    
    def run_all_tests(self) -> Dict[str, Any]:
        """Run all test cases sequentially"""
        logger.info("=" * 80)
        logger.info("STARTING INTEGRATION TEST SUITE - Fixed Transfer Flow v2")
        logger.info("=" * 80)
        
        suite_start = time.time()
        
        # Run 5 test cases
        self.run_test_case_1()  # Happy Path
        self.run_test_case_2()  # Rollback
        self.run_test_case_3()  # Retry
        self.run_test_case_4()  # Timeout
        self.run_test_case_5()  # Audit Trail
        
        suite_end = time.time()
        return self._generate_summary(suite_end - suite_start)
    
    def run_test_case_1(self):
        """Test Case 1: Happy Path - Debit and Credit Success"""
        result = TestResult(1, "Happy Path - Debit and Credit Success")
        result.start_time = time.time()
        
        try:
            logger.info("\n" + "="*80)
            logger.info("TEST CASE 1: Happy Path - Debit and Credit Success")
            logger.info("="*80)
            
            # Setup
            db_service = DatabaseService()
            mock_ledger = MockLedgerService()
            mock_ledger.set_scenario(MockLedgerScenario.SUCCESS)
            
            ledger_adapter = LedgerAdapter(mock_ledger, max_retries=3)
            state_machine = TransferStateMachine(db_service, ledger_adapter)
            controller = TransferController(db_service, state_machine)
            
            # Execute
            response, http_status = controller.initiate_transfer({
                "sender_account_id": "ACC-001",
                "recipient_account_id": "ACC-002",
                "amount": 500.0,
                "currency": "USD"
            })
            
            # Verify
            logger.info(f"Response: {response}")
            assert http_status == 200, f"Expected 200, got {http_status}"
            assert response['status'] == 'success', f"Expected success, got {response['status']}"
            assert 'confirmed in ledger' in response['message'], "Message missing expected text"
            
            transfer = db_service.get_transfer(response['transfer_id'])
            assert transfer is not None, "Transfer not found"
            assert transfer.state == TransferState.SUCCESSFUL, f"Expected SUCCESSFUL, got {transfer.state.value}"
            
            # Verify balances
            assert mock_ledger.get_balance("ACC-001") == 9500.0, "Sender balance incorrect"
            assert mock_ledger.get_balance("ACC-002") == 5500.0, "Recipient balance incorrect"
            
            # Verify audit logs
            audit_logs = db_service.get_audit_logs(transfer.transaction_id)
            assert len(audit_logs) >= 5, f"Expected >= 5 audit logs, got {len(audit_logs)}"
            
            result.passed = True
            logger.info("✓ TEST PASSED - Happy Path")
            
        except AssertionError as e:
            result.failed = True
            result.error_message = str(e)
            logger.error(f"✗ TEST FAILED: {str(e)}")
        except Exception as e:
            result.failed = True
            result.error_message = str(e)
            logger.exception(f"✗ TEST ERROR: {str(e)}")
        
        finally:
            result.end_time = time.time()
            self.results.append(result)
    
    def run_test_case_2(self):
        """Test Case 2: Debit Success to Credit Fails to Automatic Rollback"""
        result = TestResult(2, "Debit Success to Credit Fails to Automatic Rollback")
        result.start_time = time.time()
        
        try:
            logger.info("\n" + "="*80)
            logger.info("TEST CASE 2: Debit Success to Credit Fails to Automatic Rollback")
            logger.info("="*80)
            
            # Setup
            db_service = DatabaseService()
            mock_ledger = MockLedgerService()
            mock_ledger.set_scenario(MockLedgerScenario.CREDIT_FAIL)
            
            ledger_adapter = LedgerAdapter(mock_ledger, max_retries=3)
            state_machine = TransferStateMachine(db_service, ledger_adapter)
            controller = TransferController(db_service, state_machine)
            
            # Execute
            response, http_status = controller.initiate_transfer({
                "sender_account_id": "ACC-001",
                "recipient_account_id": "ACC-002",
                "amount": 500.0,
                "currency": "USD"
            })
            
            # Verify
            logger.info(f"Response: {response}")
            assert http_status == 503, f"Expected 503, got {http_status}"
            assert response['status'] == 'failed', f"Expected failed, got {response['status']}"
            
            transfer = db_service.get_transfer(response['transfer_id'])
            assert transfer is not None, "Transfer not found"
            assert transfer.state == TransferState.ROLLED_BACK, f"Expected ROLLED_BACK, got {transfer.state.value}"
            
            # Verify balances are restored
            assert mock_ledger.get_balance("ACC-001") == 10000.0, "Sender balance not restored"
            assert mock_ledger.get_balance("ACC-002") == 5000.0, "Recipient balance should be unchanged"
            
            # Verify audit logs
            audit_logs = db_service.get_audit_logs(transfer.transaction_id)
            assert len(audit_logs) >= 5, f"Expected >= 5 audit logs, got {len(audit_logs)}"
            
            # Verify rollback operation logged
            rollback_logs = [log for log in audit_logs if 'rollback' in log.operation]
            assert len(rollback_logs) > 0, "Rollback operation not logged"
            
            result.passed = True
            logger.info("✓ TEST PASSED - Automatic Rollback")
            
        except AssertionError as e:
            result.failed = True
            result.error_message = str(e)
            logger.error(f"✗ TEST FAILED: {str(e)}")
        except Exception as e:
            result.failed = True
            result.error_message = str(e)
            logger.exception(f"✗ TEST ERROR: {str(e)}")
        
        finally:
            result.end_time = time.time()
            self.results.append(result)
    
    def run_test_case_3(self):
        """Test Case 3: Network Retry - First Attempt Fails, Second Succeeds"""
        result = TestResult(3, "Network Retry - First Attempt Fails, Second Succeeds")
        result.start_time = time.time()
        
        try:
            logger.info("\n" + "="*80)
            logger.info("TEST CASE 3: Network Retry - First Attempt Fails, Second Succeeds")
            logger.info("="*80)
            
            # Setup
            db_service = DatabaseService()
            mock_ledger = MockLedgerService()
            mock_ledger.set_scenario(MockLedgerScenario.RETRY_SUCCESS)
            
            ledger_adapter = LedgerAdapter(mock_ledger, max_retries=3)
            state_machine = TransferStateMachine(db_service, ledger_adapter)
            controller = TransferController(db_service, state_machine)
            
            # Execute
            response, http_status = controller.initiate_transfer({
                "sender_account_id": "ACC-001",
                "recipient_account_id": "ACC-002",
                "amount": 500.0,
                "currency": "USD"
            })
            
            # Verify
            logger.info(f"Response: {response}")
            assert http_status == 200, f"Expected 200, got {http_status}"
            assert response['status'] == 'success', f"Expected success, got {response['status']}"
            
            transfer = db_service.get_transfer(response['transfer_id'])
            assert transfer is not None, "Transfer not found"
            assert transfer.state == TransferState.SUCCESSFUL, f"Expected SUCCESSFUL, got {transfer.state.value}"
            
            # Verify balances
            assert mock_ledger.get_balance("ACC-001") == 9500.0, "Sender balance incorrect"
            assert mock_ledger.get_balance("ACC-002") == 5500.0, "Recipient balance incorrect"
            
            result.passed = True
            logger.info("✓ TEST PASSED - Retry succeeded")
            
        except AssertionError as e:
            result.failed = True
            result.error_message = str(e)
            logger.error(f"✗ TEST FAILED: {str(e)}")
        except Exception as e:
            result.failed = True
            result.error_message = str(e)
            logger.exception(f"✗ TEST ERROR: {str(e)}")
        
        finally:
            result.end_time = time.time()
            self.results.append(result)
    
    def run_test_case_4(self):
        """Test Case 4: Timeout Protection - Credit Timeout to Rollback"""
        result = TestResult(4, "Timeout Protection - Credit Timeout to Rollback")
        result.start_time = time.time()
        
        try:
            logger.info("\n" + "="*80)
            logger.info("TEST CASE 4: Timeout Protection - Credit Timeout to Rollback")
            logger.info("="*80)
            
            # Setup
            db_service = DatabaseService()
            mock_ledger = MockLedgerService()
            mock_ledger.set_scenario(MockLedgerScenario.TIMEOUT)
            
            ledger_adapter = LedgerAdapter(mock_ledger, max_retries=1, base_timeout_sec=1)
            state_machine = TransferStateMachine(db_service, ledger_adapter)
            controller = TransferController(db_service, state_machine)
            
            # Execute
            response, http_status = controller.initiate_transfer({
                "sender_account_id": "ACC-001",
                "recipient_account_id": "ACC-002",
                "amount": 500.0,
                "currency": "USD"
            })
            
            # Verify
            logger.info(f"Response: {response}")
            assert http_status == 503, f"Expected 503, got {http_status}"
            assert response['status'] == 'failed', f"Expected failed, got {response['status']}"
            
            transfer = db_service.get_transfer(response['transfer_id'])
            assert transfer is not None, "Transfer not found"
            assert transfer.state == TransferState.FAILED, f"Expected FAILED (timeout), got {transfer.state.value}"
            
            result.passed = True
            logger.info("✓ TEST PASSED - Timeout handled correctly")
            
        except AssertionError as e:
            result.failed = True
            result.error_message = str(e)
            logger.error(f"✗ TEST FAILED: {str(e)}")
        except Exception as e:
            result.failed = True
            result.error_message = str(e)
            logger.exception(f"✗ TEST ERROR: {str(e)}")
        
        finally:
            result.end_time = time.time()
            self.results.append(result)
    
    def run_test_case_5(self):
        """Test Case 5: Audit Trail Completeness"""
        result = TestResult(5, "Audit Trail Completeness - All Operations Logged with TX-ID")
        result.start_time = time.time()
        
        try:
            logger.info("\n" + "="*80)
            logger.info("TEST CASE 5: Audit Trail Completeness - All Operations Logged with TX-ID")
            logger.info("="*80)
            
            # Setup
            db_service = DatabaseService()
            mock_ledger = MockLedgerService()
            mock_ledger.set_scenario(MockLedgerScenario.SUCCESS)
            
            ledger_adapter = LedgerAdapter(mock_ledger, max_retries=3)
            state_machine = TransferStateMachine(db_service, ledger_adapter)
            controller = TransferController(db_service, state_machine)
            
            # Execute
            response, http_status = controller.initiate_transfer({
                "sender_account_id": "ACC-001",
                "recipient_account_id": "ACC-002",
                "amount": 500.0,
                "currency": "USD"
            })
            
            # Verify
            logger.info(f"Response: {response}")
            assert http_status == 200, f"Expected 200, got {http_status}"
            
            transfer = db_service.get_transfer(response['transfer_id'])
            transaction_id = transfer.transaction_id
            
            # Verify TX-ID format
            assert transaction_id.startswith('TX-'), f"TX-ID should start with TX-: {transaction_id}"
            assert len(transaction_id) == 21, f"TX-ID should be 21 chars, got {len(transaction_id)}: {transaction_id}"
            
            # Verify all operations logged with TX-ID
            audit_logs = db_service.get_audit_logs(transaction_id)
            logger.info(f"Found {len(audit_logs)} audit log entries for TX-{transaction_id}")
            assert len(audit_logs) >= 5, f"Expected >= 5 audit logs, got {len(audit_logs)}"
            
            for log in audit_logs:
                assert log.transaction_id == transaction_id, f"Audit log TX-ID mismatch"
                logger.info(f"  - {log.operation} (state: {log.new_state})")
            
            # Verify no sensitive data in logs
            for log in audit_logs:
                if log.ledger_response:
                    assert 'password' not in log.ledger_response.lower(), "Sensitive data found in logs"
            
            # Verify reconciliation works
            all_transfers = db_service.get_all_transfers()
            assert len(all_transfers) > 0, "No transfers in database"
            
            found_transfer = False
            for t in all_transfers:
                if t.transaction_id == transaction_id:
                    found_transfer = True
                    break
            assert found_transfer, "Transfer not found in reconciliation query"
            
            result.passed = True
            logger.info("✓ TEST PASSED - Audit Trail Complete")
            
        except AssertionError as e:
            result.failed = True
            result.error_message = str(e)
            logger.error(f"✗ TEST FAILED: {str(e)}")
        except Exception as e:
            result.failed = True
            result.error_message = str(e)
            logger.exception(f"✗ TEST ERROR: {str(e)}")
        
        finally:
            result.end_time = time.time()
            self.results.append(result)
    
    def _generate_summary(self, total_duration: float) -> Dict[str, Any]:
        """Generate test execution summary"""
        passed = sum(1 for r in self.results if r.passed)
        failed = sum(1 for r in self.results if r.failed)
        total = len(self.results)
        
        logger.info(f"\n{'='*80}")
        logger.info("TEST SUMMARY")
        logger.info(f"{'='*80}")
        
        for result in self.results:
            status = "✓ PASS" if result.passed else "✗ FAIL"
            logger.info(
                f"{status} | Test {result.test_case_id}: {result.title} "
                f"({result.duration():.2f}s)"
            )
            if result.error_message:
                logger.info(f"       Error: {result.error_message}")
        
        logger.info(f"\nResults: {passed}/{total} passed, {failed}/{total} failed")
        logger.info(f"Execution time: {total_duration:.2f}s")
        logger.info(f"{'='*80}\n")
        
        return {
            "total_tests": total,
            "passed": passed,
            "failed": failed,
            "pass_rate": (passed / total * 100) if total > 0 else 0,
            "execution_time_sec": total_duration,
            "timestamp": datetime.utcnow().isoformat(),
            "results": [
                {
                    "test_id": r.test_case_id,
                    "title": r.title,
                    "status": "passed" if r.passed else "failed",
                    "duration_sec": r.duration(),
                    "error": r.error_message
                }
                for r in self.results
            ]
        }


def main():
    """Entry point for test runner"""
    runner = DirectIntegrationTestRunner()
    summary = runner.run_all_tests()
    
    # Write summary to JSON
    summary_file = "logs/test_summary.json"
    with open(summary_file, 'w') as f:
        json.dump(summary, f, indent=2)
    logger.info(f"Summary written to: {summary_file}")
    
    # Print summary
    print("\n" + "="*80)
    print("FINAL TEST RESULTS")
    print("="*80)
    print(f"Total Tests: {summary['total_tests']}")
    print(f"Passed: {summary['passed']}")
    print(f"Failed: {summary['failed']}")
    print(f"Pass Rate: {summary['pass_rate']:.1f}%")
    print(f"Execution Time: {summary['execution_time_sec']:.2f}s")
    print("="*80 + "\n")
    
    # Exit with appropriate code
    exit_code = 0 if summary['failed'] == 0 else 1
    sys.exit(exit_code)


if __name__ == '__main__':
    main()
