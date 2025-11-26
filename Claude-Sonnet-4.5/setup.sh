#!/bin/bash

# Setup script for Fixed_Transfer_Flow_v2 project
# Bootstraps development environment

echo "======================================================================"
echo "Fixed_Transfer_Flow_v2 Environment Setup"
echo "======================================================================"
echo ""

# Get script directory
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

# Check Python version
echo "Step 1: Checking Python version..."
if ! command -v python3 &> /dev/null; then
    echo "Error: Python 3 is not installed"
    exit 1
fi

python_version=$(python3 --version 2>&1 | awk '{print $2}')
echo "Found Python version: $python_version"

# Parse version
major=$(echo $python_version | cut -d. -f1)
minor=$(echo $python_version | cut -d. -f2)

if [ "$major" -lt 3 ] || { [ "$major" -eq 3 ] && [ "$minor" -lt 9 ]; }; then
    echo "Error: Python 3.9+ required, found $python_version"
    exit 1
fi

echo "✓ Python version OK"
echo ""

# Create virtual environment
echo "Step 2: Creating virtual environment..."
if [ -d "venv" ]; then
    echo "Virtual environment already exists. Skipping creation."
else
    python3 -m venv venv
    echo "✓ Virtual environment created"
fi
echo ""

# Activate virtual environment
echo "Step 3: Activating virtual environment..."
source venv/bin/activate
echo "✓ Virtual environment activated"
echo ""

# Upgrade pip
echo "Step 4: Upgrading pip..."
pip install --upgrade pip setuptools wheel > /dev/null 2>&1
echo "✓ pip upgraded"
echo ""

# Install dependencies
echo "Step 5: Installing dependencies..."
pip install -r requirements.txt
echo "✓ Dependencies installed"
echo ""

# Create necessary directories
echo "Step 6: Creating project directories..."
mkdir -p tests/results
mkdir -p logs
mkdir -p scripts
echo "✓ Directories created"
echo ""

# Set executable permissions on scripts
echo "Step 7: Setting script permissions..."
chmod +x run_tests.sh
chmod +x scripts/run_transfer_suite.sh
echo "✓ Script permissions set"
echo ""

# Run a quick validation
echo "Step 8: Validating setup..."
python3 -c "import sys; import yaml; import pytest; print('✓ All imports successful')"

if [ $? -eq 0 ]; then
    echo "✓ Setup validation passed"
else
    echo "✗ Setup validation failed"
    exit 1
fi
echo ""

echo "======================================================================"
echo "Setup Complete!"
echo "======================================================================"
echo ""
echo "To activate the environment in the future, run:"
echo "  source venv/bin/activate"
echo ""
echo "To run the test suite:"
echo "  ./run_tests.sh"
echo ""
echo "To run individual tests:"
echo "  python3 tests/run_suite.py"
echo ""
echo "Documentation:"
echo "  - Root Cause Analysis: docs/root_cause_analysis.md"
echo "  - Remediation Plan: docs/remediation_plan.md"
echo "  - Audit Schema: logs/audit_schema.json"
echo "  - Test Cases: tests/integration/transfer_cases.yaml"
echo ""
echo "======================================================================"
