import os
import sys
import time
import yaml

# Make sure src and mocks are importable
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from mocks.mock_ledger_service import mock_ledger, set_mode
from src.controllers.api_controller import APIController


with open('tests/integration/transfer_cases.yaml', 'r') as fh:
    CASES = yaml.safe_load(fh)


import pytest


@pytest.mark.parametrize('case', CASES)
def test_transfer_case(case):
    mock_ledger.reset()
    set_mode(case.get('ledger_mode'), delay_seconds=case.get('delay_seconds', 0), intermittent_fail_rate=case.get('intermittent_fail_rate', 0.5))
    api = APIController()

    res = api.initiate_transfer('acct-1', 'acct-2', 10.0, block_until_posted=case.get('block_until_posted', True), timeout=case.get('timeout', 5))
    expected = case.get('expect_state')
    status = res.get('state')

    assert status == expected, f"Expected {expected}, got {status} for case {case['id']}"

    # Additional checks
    if case['id'] == 'case_4_delay_then_succeed_with_timeout':
        # Wait for reconciliation to finish
        time.sleep(2)
        txn_status = api.get_status(res['txn_id'])
        assert txn_status.get('state') == 'success'

    if case['id'] == 'case_5_audit_verification':
        txn_status = api.get_status(res['txn_id'])
        assert txn_status and txn_status.get('state') == 'success'
