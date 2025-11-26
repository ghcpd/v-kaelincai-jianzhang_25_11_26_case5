@echo off
REM Setup script for Mobile Banking Transfer Module - Fixed_Transfer_Flow_v2
REM Windows batch version
REM Bootstraps environment, installs dependencies, validates setup

setlocal enabledelayedexpansion

echo ================================================================
echo MOBILE BANKING TRANSFER MODULE - FIXED_TRANSFER_FLOW_v2
echo Environment Setup ^& Bootstrap
echo ================================================================
echo.

REM Check Python version
echo [1/5] Checking Python version...
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found or not in PATH
    exit /b 1
)

for /f "tokens=2" %%i in ('python --version 2^>^&1') do set PYTHON_VERSION=%%i
echo Python version: %PYTHON_VERSION%
echo ^✓ Python version OK
echo.

REM Create virtual environment
echo [2/5] Creating virtual environment...
if not exist "venv" (
    python -m venv venv
    echo ^✓ Virtual environment created
) else (
    echo ^✓ Virtual environment already exists
)
echo.

REM Activate virtual environment
echo [3/5] Activating virtual environment...
call venv\Scripts\activate.bat
echo ^✓ Virtual environment activated
echo.

REM Install dependencies
echo [4/5] Installing dependencies...
python -m pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
echo ^✓ Dependencies installed
echo.

REM Validate setup
echo [5/5] Validating setup...

python -c "import flask; print(f'Flask: {flask.__version__}')" >nul 2>&1
if errorlevel 1 (
    echo ERROR: Flask import failed
    exit /b 1
)

python -c "import yaml; print(f'PyYAML: {yaml.__version__}')" >nul 2>&1
if errorlevel 1 (
    echo ERROR: PyYAML import failed
    exit /b 1
)

python -c "import pytest; print(f'pytest: {pytest.__version__}')" >nul 2>&1
if errorlevel 1 (
    echo ERROR: pytest import failed
    exit /b 1
)

echo ^✓ All imports OK
echo.

echo ================================================================
echo SETUP COMPLETE
echo ================================================================
echo.
echo Next steps:
echo 1. Run tests: python run_tests.sh
echo 2. Check logs: dir logs\
echo.

endlocal
