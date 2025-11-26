"""
Integration Test Suite Runner for Fixed_Transfer_Flow_v2

Executes all 5 required integration test cases and validates the fix.
"""

import asyncio
import json
import logging
import sys
import yaml
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any
from dataclasses import dataclass

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.controllers.transfer_controller import (
    TransferController,
    TransferRequest,
    TransferResponse
)
from src.adapters.ledger_adapter import LedgerAdapter
from src.services.compensation_service import CompensationService
from src.logging.audit_logger import AuditLogger
from src.models.transaction_state_machine import TransactionState
from mocks.mock_ledger_service import (
    MockLedgerService,
    create_reliable_ledger,
    create_flaky_ledger
)


@dataclass
class TestResult:
    """Result of a single test case."""
    test_id: str
    test_name: str
    status: str  # "PASSED", "FAILED", "ERROR"
    duration_seconds: float
    assertions_passed: int
    assertions_total: int
    error_message: str = None
    details: Dict[str, Any] = None


class TransferTestSuite:
    """Test suite runner for transfer integration tests."""
    
    def __init__(self, test_cases_file: str = "tests/integration/transfer_cases.yaml"):
        """Initialize test suite."""
        self.test_cases_file = test_cases_file
        self.test_cases = self._load_test_cases()
        self.results: List[TestResult] = []
        
        # Setup logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger("test_suite")
    
    def _load_test_cases(self) -> List[Dict]:
        """Load test cases from YAML file."""
        with open(self.test_cases_file, 'r') as f:
            data = yaml.safe_load(f)
        return data['test_cases']
    
    async def run_all_tests(self) -> Dict[str, Any]:
        """Run all test cases and return results summary."""
        self.logger.info("=" * 80)
        self.logger.info("Starting Fixed_Transfer_Flow_v2 Integration Test Suite")
        self.logger.info("=" * 80)
        
        start_time = datetime.utcnow()
        
        for test_case in self.test_cases:
            self.logger.info(f"\nRunning {test_case['id']}: {test_case['name']}")
            result = await self._run_test_case(test_case)
            self.results.append(result)
            
            # Print result
            status_symbol = "✓" if result.status == "PASSED" else "✗"
            self.logger.info(
                f"{status_symbol} {result.test_id}: {result.status} "
                f"({result.assertions_passed}/{result.assertions_total} assertions passed, "
                f"{result.duration_seconds:.2f}s)"
            )
            
            if result.error_message:
                self.logger.error(f"   Error: {result.error_message}")
        
        end_time = datetime.utcnow()
        total_duration = (end_time - start_time).total_seconds()
        
        # Generate summary
        summary = self._generate_summary(total_duration)
        self._print_summary(summary)
        
        return summary
    
    async def _run_test_case(self, test_case: Dict) -> TestResult:
        """Run a single test case."""
        test_id = test_case['id']
        test_name = test_case['name']
        start_time = datetime.utcnow()
        
        try:
            # Setup test environment
            ledger_service = self._create_ledger_service(test_case)
            ledger_adapter = LedgerAdapter(ledger_service)
            compensation_service = CompensationService(ledger_adapter)
            audit_logger = AuditLogger()
            
            controller = TransferController(
                ledger_adapter=ledger_adapter,
                compensation_service=compensation_service,
                audit_logger=audit_logger
            )
            
            # Setup test data
            test_data = test_case['test_data']
            
            # Create accounts in mock ledger
            ledger_service.create_account(
                account_number=test_data['from_account'],
                initial_balance=test_data.get('sender_initial_balance', 1000.0),
                is_locked=False
            )
            
            ledger_service.create_account(
                account_number=test_data['to_account'],
                initial_balance=test_data.get('recipient_initial_balance', 500.0),
                is_locked=test_data.get('recipient_account_locked', False)
            )
            
            # Execute transfer
            transfer_request = TransferRequest(
                from_account=test_data['from_account'],
                to_account=test_data['to_account'],
                amount=test_data['amount'],
                currency=test_data.get('currency', 'USD')
            )
            
            response = await controller.execute_transfer(transfer_request)
            
            # Run assertions
            assertions_passed, assertions_total, assertion_errors = self._run_assertions(
                test_case, response, ledger_service
            )
            
            end_time = datetime.utcnow()
            duration = (end_time - start_time).total_seconds()
            
            # Determine status
            if assertions_passed == assertions_total:
                status = "PASSED"
                error_message = None
            else:
                status = "FAILED"
                error_message = "; ".join(assertion_errors)
            
            return TestResult(
                test_id=test_id,
                test_name=test_name,
                status=status,
                duration_seconds=duration,
                assertions_passed=assertions_passed,
                assertions_total=assertions_total,
                error_message=error_message,
                details={
                    "response": {
                        "status": response.status,
                        "message": response.message,
                        "current_state": response.current_state
                    },
                    "ledger_stats": ledger_service.get_statistics()
                }
            )
            
        except Exception as e:
            end_time = datetime.utcnow()
            duration = (end_time - start_time).total_seconds()
            
            self.logger.error(f"Test {test_id} raised exception", exc_info=True)
            
            return TestResult(
                test_id=test_id,
                test_name=test_name,
                status="ERROR",
                duration_seconds=duration,
                assertions_passed=0,
                assertions_total=0,
                error_message=str(e)
            )
    
    def _create_ledger_service(self, test_case: Dict) -> MockLedgerService:
        """Create mock ledger service based on test configuration."""
        mock_config = test_case.get('mock_configuration', {}).get('ledger_service', {})
        ledger_type = mock_config.get('type', 'reliable')
        
        if ledger_type == 'reliable':
            return create_reliable_ledger()
        elif ledger_type == 'flaky':
            return create_flaky_ledger()
        else:
            # Custom configuration
            return MockLedgerService(
                base_delay_ms=mock_config.get('base_delay_ms', 100),
                timeout_probability=mock_config.get('timeout_probability', 0.0),
                network_error_probability=mock_config.get('network_error_probability', 0.0),
                service_unavailable_probability=mock_config.get('service_unavailable_probability', 0.0)
            )
    
    def _run_assertions(
        self,
        test_case: Dict,
        response: TransferResponse,
        ledger_service: MockLedgerService
    ) -> tuple:
        """Run all assertions for a test case."""
        expected = test_case['expected_results']
        assertions = test_case.get('assertions', [])
        
        assertions_passed = 0
        assertions_total = len(assertions)
        assertion_errors = []
        
        # Check API response status
        if expected['api_response']['status'] != response.status:
            assertion_errors.append(
                f"Expected status '{expected['api_response']['status']}', got '{response.status}'"
            )
        else:
            assertions_passed += 1
        
        # Check final state
        if expected['final_state'] != response.current_state:
            assertion_errors.append(
                f"Expected state '{expected['final_state']}', got '{response.current_state}'"
            )
        else:
            assertions_passed += 1
        
        # Check account balances if specified
        balance_checks = 0
        if 'account_balances' in expected:
            balances = expected['account_balances']
            test_data = test_case['test_data']
            
            if 'sender_final_balance' in balances:
                balance_checks += 1
                sender_account = ledger_service.get_account(test_data['from_account'])
                if sender_account and abs(sender_account.balance - balances['sender_final_balance']) < 0.01:
                    assertions_passed += 1
                else:
                    actual_balance = sender_account.balance if sender_account else "N/A"
                    assertion_errors.append(
                        f"Expected sender balance {balances['sender_final_balance']}, got {actual_balance}"
                    )
            
            if 'recipient_final_balance' in balances:
                balance_checks += 1
                recipient_account = ledger_service.get_account(test_data['to_account'])
                if recipient_account and abs(recipient_account.balance - balances['recipient_final_balance']) < 0.01:
                    assertions_passed += 1
                else:
                    actual_balance = recipient_account.balance if recipient_account else "N/A"
                    assertion_errors.append(
                        f"Expected recipient balance {balances['recipient_final_balance']}, got {actual_balance}"
                    )
        
        # Additional assertions from test case (status + final_state + balance checks)
        assertions_total += 2 + balance_checks
        
        return assertions_passed, assertions_total, assertion_errors
    
    def _generate_summary(self, total_duration: float) -> Dict[str, Any]:
        """Generate test results summary."""
        passed = sum(1 for r in self.results if r.status == "PASSED")
        failed = sum(1 for r in self.results if r.status == "FAILED")
        errors = sum(1 for r in self.results if r.status == "ERROR")
        total = len(self.results)
        
        return {
            "suite_name": "Fixed_Transfer_Flow_v2 Integration Tests",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "total_tests": total,
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "success_rate": (passed / total * 100) if total > 0 else 0,
            "total_duration_seconds": total_duration,
            "results": [
                {
                    "test_id": r.test_id,
                    "test_name": r.test_name,
                    "status": r.status,
                    "duration_seconds": r.duration_seconds,
                    "assertions_passed": r.assertions_passed,
                    "assertions_total": r.assertions_total,
                    "error_message": r.error_message
                }
                for r in self.results
            ]
        }
    
    def _print_summary(self, summary: Dict[str, Any]):
        """Print test results summary."""
        self.logger.info("\n" + "=" * 80)
        self.logger.info("TEST RESULTS SUMMARY")
        self.logger.info("=" * 80)
        self.logger.info(f"Total Tests: {summary['total_tests']}")
        self.logger.info(f"Passed: {summary['passed']} ✓")
        self.logger.info(f"Failed: {summary['failed']} ✗")
        self.logger.info(f"Errors: {summary['errors']} ⚠")
        self.logger.info(f"Success Rate: {summary['success_rate']:.1f}%")
        self.logger.info(f"Total Duration: {summary['total_duration_seconds']:.2f}s")
        self.logger.info("=" * 80)
        
        # Save results to JSON
        results_file = Path("tests/results/test_results.json")
        results_file.parent.mkdir(parents=True, exist_ok=True)
        with open(results_file, 'w') as f:
            json.dump(summary, f, indent=2)
        
        self.logger.info(f"\nResults saved to: {results_file}")


async def main():
    """Main entry point."""
    suite = TransferTestSuite()
    summary = await suite.run_all_tests()
    
    # Exit with appropriate code
    if summary['failed'] > 0 or summary['errors'] > 0:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    asyncio.run(main())
