import time
from typing import Tuple

class LedgerAdapter:
    """Adapter wrapping a ledger service. The adapter is responsible for idempotency and retries.
    It uses a ledger client provided (mock or real) and exposes a post_transfer method.
    Returns (success, result) where result is a ledger reference or error info.
    """
    def __init__(self, ledger_client, max_retries=3, retry_delay=0.5):
        self.ledger_client = ledger_client
        self.max_retries = max_retries
        self.retry_delay = retry_delay

    def post_transfer(self, txn_id: str, debit_account: str, credit_account: str, amount: float) -> Tuple[bool, dict]:
        attempt = 0
        last_error = None
        while attempt < self.max_retries:
            try:
                attempt += 1
                # Query the ledger first to see if txn already posted
                try:
                    existing = self.ledger_client.get_transaction_status(txn_id)
                    if existing.get("status") == "posted":
                        return True, existing
                except Exception:
                    # No existing record or ledger unavailable; proceed to post
                    pass
                # ledger_client is expected to provide idempotent post_transaction
                result = self.ledger_client.post_transaction(txn_id, debit_account, credit_account, amount)
                return True, result
            except Exception as ex:
                last_error = ex
                time.sleep(self.retry_delay * attempt)
        return False, {"error": str(last_error)}
