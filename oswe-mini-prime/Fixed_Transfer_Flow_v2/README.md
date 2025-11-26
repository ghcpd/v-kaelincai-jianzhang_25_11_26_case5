# Fixed_Transfer_Flow_v2 — Transfer Consistency

This repo simulates the transfer flow and remediation for the "false success" defect.

## Overview
- Ensures that the API only returns `Transfer Successful` after the ledger has confirmed both debit and credit.
- Implements retry and compensation style mechanisms and structured logging with a unique transaction ID.
- Provides a test harness driven by YAML scenarios to exercise success, failures, retries, timeouts, and audit checks.

## Quick start
1. Create a Python environment and install requirements (or simply run `setup.sh`):

```bash
bash setup.sh
```

2. Run the transfer test suite using the provided script:

```bash
bash scripts/run_transfer_suite.sh
```

3. Or run via pytest:

```bash
bash run_tests.sh
```

## Project structure
- `src/` — controllers, services, adapters (transfer service and state machine)
- `mocks/` — a simulated ledger with configurable behaviors
- `tests/` — the test harness and YAML-driven integration scenarios
- `docs/` — root cause analysis and remediation plan
- `logs/audit_schema.json` — structured logging schema and example lines

## Notes
- `fast_ack` parameter is present to simulate the broken behavior (not enabled by default in the tests), and must be disabled in production.
- This code is an example/test harness and does not connect to any real ledger system.
