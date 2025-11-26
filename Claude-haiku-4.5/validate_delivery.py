"""
Quick validation script - ensures all modules can be imported
Run this to verify delivery is complete and importable
"""

import sys
import os

# Add src to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

print("="*80)
print("DELIVERY VALIDATION - Module Import Check")
print("="*80)
print()

modules_to_check = [
    ('src.models', 'Data models (Transfer, TransferState, AuditLog)'),
    ('src.adapters', 'Ledger adapter (synchronous, timeout, retry)'),
    ('src.state_machine', 'Transfer state machine (orchestration, rollback)'),
    ('src.controllers', 'HTTP controller (synchronous endpoint)'),
    ('src.database', 'Database service (in-memory)'),
    ('mocks.mock_ledger_service', 'Mock ledger service (testing)'),
    ('tests.run_suite', 'Integration test runner'),
]

all_ok = True

for module_name, description in modules_to_check:
    try:
        __import__(module_name)
        print(f"✓ {module_name:30s} - {description}")
    except ImportError as e:
        print(f"✗ {module_name:30s} - ERROR: {str(e)}")
        all_ok = False
    except Exception as e:
        print(f"✗ {module_name:30s} - UNEXPECTED: {str(e)}")
        all_ok = False

print()

if all_ok:
    print("✓ ALL MODULES IMPORTABLE - Delivery complete!")
    print()
    print("Next steps:")
    print("1. Review documentation: cat docs/root_cause_analysis.md")
    print("2. Setup environment: python setup.py")
    print("3. Run tests: python run_tests.sh")
    sys.exit(0)
else:
    print("✗ Some modules failed to import")
    sys.exit(1)
