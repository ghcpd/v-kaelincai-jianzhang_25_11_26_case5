#!/usr/bin/env python3
"""
Main test suite runner
Single-command entry point for executing all integration tests
"""

import sys
import os

# Add src to path so imports work
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tests.run_suite import IntegrationTestRunner

if __name__ == '__main__':
    runner = IntegrationTestRunner('tests/integration/transfer_cases.yaml')
    summary = runner.run_all_tests()
    
    # Output JSON summary
    import json
    print("\n" + "="*80)
    print("JSON SUMMARY")
    print("="*80)
    print(json.dumps(summary, indent=2))
    
    sys.exit(0 if summary['failed'] == 0 else 1)
