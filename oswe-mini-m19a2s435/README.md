# Fixed_Transfer_Flow_v2 - Transfer Consistency Project

This workspace contains a small Python simulation of the transfer flow and a remediation plan to eliminate "false success" confirmations when transactions are not posted to the core ledger.

How to run the test suite:
- On Unix/macOS: `bash scripts/run_transfer_suite.sh`
- On Windows PowerShell: `.\scripts\run_transfer_suite.ps1`

Files of interest:
- `src/` - transfer service, adapters, state machine, and logging utilities.
- `mocks/` - mock ledger service for simulating ledger behavior.
- `tests/integration/transfer_cases.yaml` - five test scenarios described in the project request.
- `tests/run_suite.py` - harness to execute all test cases and print the results.
- `docs/` - root cause analysis and remediation plan.
- `logs/audit_schema.json` - structured logging schema for auditing.

Deployment/Integration notes in `docs/remediation_plan.md`.
