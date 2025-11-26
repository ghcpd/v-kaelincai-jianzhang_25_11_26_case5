#!/usr/bin/env bash
set -euo pipefail

echo "Running transfer suite (integration harness)..."
python -u tests/run_suite.py --cases tests/integration/transfer_cases.yaml
