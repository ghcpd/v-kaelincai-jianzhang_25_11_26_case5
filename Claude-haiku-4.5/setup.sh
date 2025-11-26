#!/bin/bash
# Setup script for Mobile Banking Transfer Module - Fixed_Transfer_Flow_v2
# Bootstraps environment, installs dependencies, validates setup

set -e  # Exit on any error

echo "================================================================"
echo "MOBILE BANKING TRANSFER MODULE - FIXED_TRANSFER_FLOW_v2"
echo "Environment Setup & Bootstrap"
echo "================================================================"
echo

# Check Python version
echo "[1/5] Checking Python version..."
python_version=$(python3 --version 2>&1 | awk '{print $2}')
echo "Python version: $python_version"
if ! python3 -c 'import sys; exit(0 if sys.version_info >= (3, 8) else 1)'; then
    echo "ERROR: Python 3.8+ required"
    exit 1
fi
echo "✓ Python version OK"
echo

# Create virtual environment (optional but recommended)
echo "[2/5] Creating virtual environment..."
if [ ! -d "venv" ]; then
    python3 -m venv venv
    echo "✓ Virtual environment created"
else
    echo "✓ Virtual environment already exists"
fi
echo

# Activate virtual environment
echo "[3/5] Activating virtual environment..."
source venv/bin/activate
echo "✓ Virtual environment activated"
echo

# Install dependencies
echo "[4/5] Installing dependencies..."
pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
echo "✓ Dependencies installed"
echo

# Validate setup
echo "[5/5] Validating setup..."

# Check imports
python3 -c "import flask; print(f'Flask: {flask.__version__}')" || {
    echo "ERROR: Flask import failed"
    exit 1
}

python3 -c "import yaml; print(f'PyYAML: {yaml.__version__}')" || {
    echo "ERROR: PyYAML import failed"
    exit 1
}

python3 -c "import pytest; print(f'pytest: {pytest.__version__}')" || {
    echo "ERROR: pytest import failed"
    exit 1
}

echo "✓ All imports OK"
echo

echo "================================================================"
echo "SETUP COMPLETE"
echo "================================================================"
echo
echo "Next steps:"
echo "1. Activate virtual environment: source venv/bin/activate"
echo "2. Run tests: ./run_tests.sh"
echo "3. Check logs: ls -la logs/"
echo
