"""
Mock Ledger Service that simulates a core ledger for debit/credit operations.
Supports success, deterministic failure, network error (retry-able), and timeouts.
"""
import time
import threading
from typing import Dict, Any
from enum import Enum


class Behavior(Enum):
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    NETWORK_ERROR = "NETWORK_ERROR"
    TIMEOUT = "TIMEOUT"


class MockLedgerService:
    def __init__(self):
        # tx_id -> single Behavior | list[Behavior]
        self.behaviors = {}
        self.default_behavior = Behavior.SUCCESS
        self.delay = 0.1
        self.lock = threading.Lock()
        self.store = {}  # simple post record, key -> list of post entries

    def configure_tx(self, tx_id: str, behavior: Behavior):
        with self.lock:
            self.behaviors[tx_id] = behavior

    def configure_tx_sequence(self, tx_id: str, behavior_sequence):
        """Provide a list of Behavior values to be used sequentially for repeated post calls."""
        with self.lock:
            self.behaviors[tx_id] = list(behavior_sequence)

    def set_default_behavior(self, behavior: Behavior):
        with self.lock:
            self.default_behavior = behavior

    def set_global_delay(self, seconds: float):
        self.delay = seconds

    def post(self, tx_id: str, account: str, amount: float, operation: str) -> Dict[str, Any]:
        """
        operation: 'debit' or 'credit'
        Returns dict: {success: bool, detail: '...' }
        """
        b = self.behaviors.get(tx_id, self.default_behavior)
        if isinstance(b, list):
            # pop the first element for this call
            with self.lock:
                behavior = b.pop(0) if b else self.default_behavior
                self.behaviors[tx_id] = b
        else:
            behavior = b

        # simulate delay
        if behavior == Behavior.TIMEOUT:
            # block beyond any client timeout
            time.sleep(self.delay * 10)
        else:
            time.sleep(self.delay)

        if behavior == Behavior.SUCCESS:
            key = f"{tx_id}:{operation}"
            if key not in self.store:
                self.store[key] = []
            self.store[key].append({"account": account, "amount": amount, "timestamp": time.time()})
            return {"success": True, "detail": "posted"}
        elif behavior == Behavior.FAILURE:
            return {"success": False, "detail": "ledger business failure"}
        elif behavior == Behavior.NETWORK_ERROR:
            # simulate transient network error
            return {"success": False, "detail": "network error"}
        elif behavior == Behavior.TIMEOUT:
            return {"success": False, "detail": "timeout"}
        else:
            return {"success": False, "detail": "unknown behavior"}

    def get_posted(self, tx_id: str, operation: str):
        return self.store.get(f"{tx_id}:{operation}")  # returns list of entries or None

    def reset(self):
        with self.lock:
            self.behaviors.clear()
            self.store.clear()


# Singleton
ledger = MockLedgerService()
