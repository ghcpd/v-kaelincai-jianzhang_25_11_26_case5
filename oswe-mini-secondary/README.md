# Fixed_Transfer_Flow_v2 — Transfer Consistency Fix Demo

This workspace contains a minimal, testable prototype showing a robust transfer flow that ensures the system reports success only after ledger confirmations for both debit and credit legs.

Quick commands

- Install dependencies (Linux / macOS / WSL):
  - bash scripts/setup.sh
- Run the pytest suite (recommended):
  - bash run_tests.sh
- Run the integration harness (example):
  - bash scripts/run_transfer_suite.sh

Files of interest
- src/: transfer implementation (controller, service, adapters)
- mocks/mock_ledger_service.py: simulated ledger for tests
- tests/: pytest cases and a simple harness
- docs/: root cause analysis and remediation plan
- logs/audit_schema.json: schema for structured logs
