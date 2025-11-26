"""A simulated ledger service implementing simple deterministic behaviors.

It supports operations: post(operation, account, amount, tx_id)
Behavior is controlled by a per-transaction behavior map or defaults to success.
"""
import time
from typing import Dict


class MockLedgerClient:
    def __init__(self, behavior_map: Dict[str, dict] = None, default_delay: float = 0):
        """behavior_map: {
            tx_id: { 'debit': 'success'|'fail'|'timeout'|'partial', 'credit': ... }
        }
        """
        self.behavior_map = behavior_map or {}
        self.default_delay = default_delay

    def post(self, op: str, account: str, amount: float, tx_id: str):
        # Simulate delay
        if self.default_delay:
            time.sleep(self.default_delay)

        behavior = self.behavior_map.get(tx_id, {})
        outcome = behavior.get(op, "success")

        if outcome == "success":
            return {"status": "posted", "account": account, "amount": amount, "tx_id": tx_id}
        elif outcome == "fail":
            raise Exception("ledger rejected operation")
        elif outcome == "timeout":
            # simulate network failure
            raise Exception("network timeout")
        elif outcome == "partial":
            # Return a success-like payload but missing a confirmed flag to simulate a partial post
            return {"status": "partial", "account": account, "amount": amount, "tx_id": tx_id}
        else:
            raise Exception(f"unknown behavior outcome {outcome}")
