import time
from typing import Dict

class MockLedgerService:
    def __init__(self):
        # simulated storage of posted transactions by txn_id
        self._store: Dict[str, dict] = {}
        self.behavior = {
            "mode": "always_succeed",  # or 'always_fail', 'intermittent', 'delay'
            "delay_seconds": 0,
            "intermittent_fail_rate": 0.5
        }

    def configure(self, mode: str = "always_succeed", delay_seconds: float = 0, intermittent_fail_rate: float = 0.5):
        self.behavior["mode"] = mode
        self.behavior["delay_seconds"] = delay_seconds
        self.behavior["intermittent_fail_rate"] = intermittent_fail_rate

    def post_transaction(self, txn_id, debit_account, credit_account, amount):
        # Simulate idempotency: return existing if posted
        if txn_id in self._store and self._store[txn_id].get("status") == "posted":
            return self._store[txn_id]

        mode = self.behavior.get("mode")
        delay = self.behavior.get("delay_seconds", 0)
        if delay:
            time.sleep(delay)

        if mode == "always_succeed":
            ref = {"ledger_ref": "LREF-" + txn_id, "status": "posted"}
            self._store[txn_id] = ref
            return ref
        elif mode == "always_fail":
            raise Exception("ledger.error: permanent failure")
        elif mode == "intermittent":
            import random
            if random.random() < self.behavior.get("intermittent_fail_rate", 0.5):
                raise Exception("ledger.error: intermittent failure")
            ref = {"ledger_ref": "LREF-" + txn_id, "status": "posted"}
            self._store[txn_id] = ref
            return ref
        elif mode == "delay_then_succeed":
            # simulate transient failure first, then succeed when retried
            if txn_id not in self._store or self._store[txn_id].get("status") != "pending_then_posted":
                # first attempt: mark pending and raise
                self._store[txn_id] = {"ledger_ref": None, "status": "pending_then_posted"}
                raise Exception("ledger.error: transient delay")
            # subsequent call: make it posted
            ref = {"ledger_ref": "LREF-" + txn_id, "status": "posted"}
            self._store[txn_id] = ref
            return ref
        else:
            raise Exception("ledger.error: unknown mode")

    def get_transaction_status(self, txn_id):
        if txn_id in self._store:
            return self._store[txn_id]
        return {"status": "not_found"}

    def reset(self):
        self._store = {}
        self.behavior = {"mode": "always_succeed", "delay_seconds": 0, "intermittent_fail_rate": 0.5}


# demo helpers
mock_ledger = MockLedgerService()

def set_mode(mode, delay_seconds=0, intermittent_fail_rate=0.5):
    mock_ledger.configure(mode=mode, delay_seconds=delay_seconds, intermittent_fail_rate=intermittent_fail_rate)


if __name__ == "__main__":
    set_mode("always_succeed")
    print(mock_ledger.post_transaction("test-1", "A1", "B1", 10.0))