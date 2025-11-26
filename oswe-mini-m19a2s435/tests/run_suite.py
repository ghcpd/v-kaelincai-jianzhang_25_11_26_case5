import yaml
import time
import sys
from mocks.mock_ledger_service import mock_ledger, set_mode
from src.controllers.api_controller import APIController


def run_case(case):
    print(f"Running case: {case['id']} - {case.get('description')}")
    mock_ledger.reset()
    set_mode(case.get('ledger_mode'), delay_seconds=case.get('delay_seconds', 0), intermittent_fail_rate=case.get('intermittent_fail_rate', 0.5))
    api = APIController()

    res = api.initiate_transfer("acct-1", "acct-2", 10.0, block_until_posted=case.get('block_until_posted', True), timeout=case.get('timeout', 5))
    expected = case.get('expect_state')
    status = res.get('state')

    pass_fail = status == expected
    print(f"Expected: {expected} got: {status} => {'PASS' if pass_fail else 'FAIL'}")

    # Additional verification for audit logs or ledger status
    if case['id'] == 'case_4_delay_then_succeed_with_timeout':
        # Wait for background reconciliation if any
        time.sleep(2)
        txn_status = api.get_status(res['txn_id'])
        print("Background txn status: ", txn_status)
    if case['id'] == 'case_5_audit_verification':
        # Confirm ledger has the transaction
        txn_status = retry_ledger_query(api, res['txn_id'])
        print("Ledger txn status: ", txn_status)

    return pass_fail


def retry_ledger_query(api, txn_id, attempts=3, delay=0.5):
    for _ in range(attempts):
        s = api.get_status(txn_id)
        if s and s.get('state') == 'success':
            return s
        time.sleep(delay)
    return s


if __name__ == '__main__':
    with open('tests/integration/transfer_cases.yaml', 'r') as fh:
        cases = yaml.safe_load(fh)

    results = []
    for case in cases:
        try:
            ok = run_case(case)
            results.append((case['id'], ok))
        except Exception as ex:
            print('Case error', ex)
            results.append((case['id'], False))

    print('\nSummary:')
    passed = sum(1 for _, ok in results if ok)
    print(f'Passed {passed}/{len(results)}')
    for cid, ok in results:
        print(f' - {cid}: {"PASS" if ok else "FAIL"}')

    sys.exit(0 if passed == len(results) else 1)
