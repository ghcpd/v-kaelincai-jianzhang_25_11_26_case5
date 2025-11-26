#!/usr/bin/env bash
set -euo pipefail

echo "Setting up python environment and installing dependencies..."
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

echo "Done. You can run the transfer suite via scripts/run_transfer_suite.sh"
