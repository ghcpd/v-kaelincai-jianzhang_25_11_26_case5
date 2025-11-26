#!/usr/bin/env bash
set -euo pipefail

echo "Running pytest suite (unit + integration tests)..."
pytest -q
