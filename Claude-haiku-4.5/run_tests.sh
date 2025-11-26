#!/usr/bin/env python3
"""
Test runner wrapper - calls scripts/run_transfer_suite.sh
Provides pass/fail reporting with key metrics
"""

import subprocess
import sys
import json

def main():
    """Run test suite and report results"""
    print("="*80)
    print("FIXED TRANSFER FLOW v2 - INTEGRATION TEST SUITE")
    print("="*80)
    print()
    
    # Run tests via subprocess
    result = subprocess.run(
        [sys.executable, "scripts/run_transfer_suite.sh"],
        cwd="c:\\workSpace",
        capture_output=True,
        text=True
    )
    
    print(result.stdout)
    if result.stderr:
        print("STDERR:", result.stderr)
    
    sys.exit(result.returncode)

if __name__ == '__main__':
    main()
