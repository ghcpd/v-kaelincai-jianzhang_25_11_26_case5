#!/bin/bash

# Transfer Test Suite Runner
# Single-command runner for all integration tests

echo "======================================================================"
echo "Fixed_Transfer_Flow_v2 Integration Test Suite"
echo "======================================================================"
echo ""

# Get script directory
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PROJECT_ROOT="$( cd "$SCRIPT_DIR/.." && pwd )"

# Navigate to project root
cd "$PROJECT_ROOT"

# Check Python version
echo "Checking Python version..."
python_version=$(python3 --version 2>&1 | awk '{print $2}')
echo "Python version: $python_version"

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "Virtual environment not found. Please run setup.sh first."
    exit 1
fi

# Activate virtual environment
echo "Activating virtual environment..."
source venv/bin/activate

# Install/update dependencies
echo "Checking dependencies..."
pip install -q -r requirements.txt

# Create results directory
mkdir -p tests/results

# Set PYTHONPATH
export PYTHONPATH="$PROJECT_ROOT:$PYTHONPATH"

# Run the test suite
echo ""
echo "======================================================================"
echo "Running Integration Tests..."
echo "======================================================================"
echo ""

python3 tests/run_suite.py

# Capture exit code
exit_code=$?

# Generate report
echo ""
echo "======================================================================"
echo "Test Execution Complete"
echo "======================================================================"

if [ $exit_code -eq 0 ]; then
    echo "✓ All tests passed!"
    echo ""
    echo "Results: tests/results/test_results.json"
else
    echo "✗ Some tests failed. See details above."
    echo ""
    echo "Results: tests/results/test_results.json"
fi

# Deactivate virtual environment
deactivate

exit $exit_code
