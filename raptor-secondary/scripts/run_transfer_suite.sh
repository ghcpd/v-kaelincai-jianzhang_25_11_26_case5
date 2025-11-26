#!/usr/bin/env bash
set -euo pipefail

# Run transfer integration suite
# Usage: scripts/run_transfer_suite.sh [--cases path_to_yaml] [--audit-schema path] [--max-retries N] [--report path]

ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
export PYTHONPATH="$ROOT_DIR/src:$ROOT_DIR/mocks:$PYTHONPATH"

python "$ROOT_DIR/tests/run_suite.py" "$@"
