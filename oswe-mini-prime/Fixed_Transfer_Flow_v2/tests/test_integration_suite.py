import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from tests.run_suite import run_all


def test_integration_scenarios():
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    scenarios_file = os.path.join(repo_root, 'tests', 'integration', 'transfer_cases.json')
    if not os.path.exists(scenarios_file):
        scenarios_file = os.path.join(repo_root, 'tests', 'integration', 'transfer_cases.yaml')
    assert run_all(scenarios_file)
