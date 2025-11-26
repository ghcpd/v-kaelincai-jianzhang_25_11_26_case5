"""
Integration test runner for Fixed Transfer Flow v2
Executes five test cases and reports pass/fail with metrics
"""

import sys
import logging
import json
import time
from datetime import datetime
from typing import Dict, List, Any

import yaml

from src.models import TransferState
from src.database import DatabaseService
from src.adapters import LedgerAdapter
from src.state_machine import TransferStateMachine
from src.controllers import TransferController
from mocks.mock_ledger_service import MockLedgerService, MockLedgerScenario

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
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
        self.duration_sec = 0.0
        self.details = {}
    
    def duration(self):
        return self.end_time - self.start_time if self.end_time and self.start_time else 0


class IntegrationTestRunner:
    """Runs integration test suite for transfer module"""
    
    def __init__(self, test_cases_file: str = "tests/integration/transfer_cases.yaml"):
        """
        Initialize test runner.
        
        Args:
            test_cases_file: Path to test cases YAML file
        """
        self.test_cases_file = test_cases_file
        self.test_cases = []
        self.results = []
        self.load_test_cases()
    
    def load_test_cases(self):
        """Load test cases from YAML file"""
        try:
            with open(self.test_cases_file, 'r') as f:
                data = yaml.safe_load(f)
                self.test_cases = data.get('test_cases', [])
                logger.info(f"Loaded {len(self.test_cases)} test cases")
        except FileNotFoundError:
            logger.error(f"Test cases file not found: {self.test_cases_file}")
            sys.exit(1)
        except yaml.YAMLError as e:
            logger.error(f"YAML parsing error: {e}")
            sys.exit(1)
    
    def run_all_tests(self) -> Dict[str, Any]:
        """
        Run all test cases sequentially.
        
        Returns:
            Summary dict with pass/fail counts and execution time
        """
        logger.info("=" * 80)
        logger.info("STARTING INTEGRATION TEST SUITE")
        logger.info("=" * 80)
        
        suite_start = time.time()
        
        for test_case in self.test_cases:
            result = self.run_test_case(test_case)
            self.results.append(result)
        
        suite_end = time.time()
        
        return self._generate_summary(suite_end - suite_start)
    
    def run_test_case(self, test_case: Dict[str, Any]) -> TestResult:
        """
        Run single test case.
        
        Args:
            test_case: Test case dict from YAML
            
        Returns:
            TestResult with pass/fail status
        """
        case_id = test_case.get('case_id')
        title = test_case.get('title')
        
        result = TestResult(case_id, title)
        result.start_time = time.time()
        
        try:
            logger.info(f"\n{'='*80}")
            logger.info(f"TEST CASE {case_id}: {title}")
            logger.info(f"{'='*80}")
            
            # Setup
            db_service = DatabaseService()
            mock_ledger = MockLedgerService()
            
            # Set scenario
            scenario_name = test_case.get('precondition', {}).get('ledger_scenario')
            scenario = MockLedgerScenario[scenario_name.upper()]
            mock_ledger.set_scenario(scenario)
            
            ledger_adapter = LedgerAdapter(mock_ledger, max_retries=3)
            state_machine = TransferStateMachine(db_service, ledger_adapter)
            controller = TransferController(db_service, state_machine)
            
            # Execute transfer request
            logger.info(f"Executing transfer request...")
            response, http_status = controller.initiate_transfer(
                test_case.get('request')
            )
            
            # Verify expectations
            logger.info(f"Verifying expectations...")
            self._verify_outcome(result, response, http_status, test_case, db_service)
            
            result.passed = True
            logger.info(f"✓ TEST PASSED")
            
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
        
        return result
    
    def _verify_outcome(
        self,
        result: TestResult,
        response: Dict,
        http_status: int,
        test_case: Dict,
        db_service: DatabaseService
    ):
        """
        Verify test case expectations against actual outcome.
        
        Args:
            result: TestResult object to populate with details
            response: API response
            http_status: HTTP status code
            test_case: Test case dict
            db_service: Database service instance
        """
        expected = test_case.get('expected_outcome', {})
        
        # 1. Verify HTTP status
        expected_status = expected.get('http_status')
        assert http_status == expected_status, \
            f"HTTP status mismatch: expected {expected_status}, got {http_status}"
        logger.info(f"✓ HTTP status: {http_status}")
        
        # 2. Verify response status
        expected_response_status = expected.get('response_status')
        assert response.get('status') == expected_response_status, \
            f"Response status mismatch: expected {expected_response_status}, got {response.get('status')}"
        logger.info(f"✓ Response status: {response.get('status')}")
        
        # 3. Verify message contains expected text
        expected_message_part = expected.get('message_contains')
        if expected_message_part:
            assert expected_message_part in response.get('message', ''), \
                f"Message '{expected_message_part}' not found in: {response.get('message')}"
            logger.info(f"✓ Message contains: '{expected_message_part}'")
        
        # 4. Verify transfer state
        if response.get('transfer_id'):
            transfer = db_service.get_transfer(response['transfer_id'])
            assert transfer, "Transfer not found in database"
            
            expected_state = expected.get('transfer_state')
            assert transfer.state.value == expected_state, \
                f"Transfer state mismatch: expected {expected_state}, got {transfer.state.value}"
            logger.info(f"✓ Transfer state: {transfer.state.value}")
            
            result.details['transfer_id'] = transfer.id
            result.details['transaction_id'] = transfer.transaction_id
            result.details['state'] = transfer.state.value
            
            # 5. Verify audit logs
            audit_logs = db_service.get_audit_logs(transfer.transaction_id)
            expected_operations = expected.get('audit_log_operations', [])
            
            if expected_operations:
                assert len(audit_logs) >= len(expected_operations), \
                    f"Audit log count mismatch: expected >={len(expected_operations)}, got {len(audit_logs)}"
                logger.info(f"✓ Audit logs: {len(audit_logs)} entries")
                
                # Verify all operations have transaction_id
                for log in audit_logs:
                    assert log.transaction_id, "Audit log missing transaction_id"
                logger.info(f"✓ All audit logs have transaction_id")
                
                result.details['audit_log_count'] = len(audit_logs)
    
    def _generate_summary(self, total_duration: float) -> Dict[str, Any]:
        """
        Generate test execution summary.
        
        Returns:
            Summary dict
        """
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
        logger.info(f"{'='*80}")
        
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
                    "error": r.error_message,
                    "details": r.details
                }
                for r in self.results
            ]
        }


def main():
    """Entry point for test runner"""
    runner = IntegrationTestRunner(
        test_cases_file="tests/integration/transfer_cases.yaml"
    )
    summary = runner.run_all_tests()
    
    # Write summary to JSON
    summary_file = "logs/test_summary.json"
    with open(summary_file, 'w') as f:
        json.dump(summary, f, indent=2)
    logger.info(f"Summary written to: {summary_file}")
    
    # Exit with appropriate code
    exit_code = 0 if summary['failed'] == 0 else 1
    sys.exit(exit_code)


if __name__ == '__main__':
    main()
