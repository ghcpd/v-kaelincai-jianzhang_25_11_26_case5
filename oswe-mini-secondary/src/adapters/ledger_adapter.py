import time
from typing import Tuple

class LedgerError(Exception):
    pass


class LedgerAdapter:
    """Adapter that talks to the core ledger. In production this would be an HTTP client or RPC.
    For Fixed_Transfer_Flow_v2 we're using a mocked ledger service in tests.
    """

    def __init__(self, ledger_client, max_retries: int = 3, retry_interval: float = 0.1):
        self.client = ledger_client
        self.max_retries = max_retries
        self.retry_interval = retry_interval

    def post(self, ledger_op: str, account: str, amount: float, tx_id: str) -> Tuple[bool, dict]:
        attempts = 0
        last_exc = None
        while attempts < self.max_retries:
            attempts += 1
            try:
                resp = self.client.post(ledger_op, account, amount, tx_id)
                return True, resp
            except Exception as ex:
                # transient network or service error — retry
                time.sleep(self.retry_interval)
                last_exc = ex
        raise LedgerError(f"Failed to post to ledger after {attempts} attempts: {last_exc}")
