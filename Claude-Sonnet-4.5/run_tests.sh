#!/bin/bash

# Wrapper script for running transfer test suite
# Calls scripts/run_transfer_suite.sh

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"

bash "$SCRIPT_DIR/scripts/run_transfer_suite.sh"
