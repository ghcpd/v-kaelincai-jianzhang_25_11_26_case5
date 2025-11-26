import time
import uuid
from typing import Tuple
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from src.state_machine.transaction_state import Transaction, TransactionState
from src.utils.logger import StructuredLogger


class TransferService:
    def __init__(self, ledger_adapter, ledger_client, default_timeout=5.0):
        self.ledger_adapter = ledger_adapter
        self.ledger_client = ledger_client
        self.transactions = {}  # In-memory store for demo; replace with DB in production
        self.logger = StructuredLogger("transfer_service")
        self.default_timeout = default_timeout

    def _new_txn_id(self):
        return str(uuid.uuid4())

    def create_transfer(self, debit_account, credit_account, amount) -> Transaction:
        txn_id = self._new_txn_id()
        txn = Transaction(txn_id, debit_account, credit_account, amount)
        self.transactions[txn_id] = txn
        self.logger.info("txn.created", txn_id=txn_id, debit_account_masked=self._mask(debit_account), amount=amount)
        return txn

    def post_transfer_with_confirmation(self, txn: Transaction, timeout=None) -> Tuple[TransactionState, dict]:
        timeout = timeout or self.default_timeout
        start = time.time()
        txn.state = TransactionState.PROCESSING
        txn.attempts += 1
        self.logger.info("txn.processing", txn_id=txn.txn_id)
        # To avoid blocking the API call beyond the allowed timeout, execute post_transfer in a worker
        # and only wait up to `timeout` seconds for a result.
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(self.ledger_adapter.post_transfer, txn.txn_id, txn.debit_account, txn.credit_account, txn.amount)
            try:
                success, result = future.result(timeout=timeout)
                if success:
                    txn.state = TransactionState.SUCCESS
                    self.logger.info("txn.success", txn_id=txn.txn_id, ledger_ref=result.get("ledger_ref"))
                    return txn.state, result
                else:
                    # Post failed within timeout; fallback to polling
                    self.logger.warn("txn.post_failed", txn_id=txn.txn_id, reason=result.get("error"))
            except TimeoutError:
                # The post did not complete within timeout -- mark as in progress and continue in background
                self.logger.warn("txn.post_timeout", txn_id=txn.txn_id)
                txn.state = TransactionState.IN_PROGRESS
                # Fire-and-forget reconciliation worker for eventual completion
                # We call reconcile_background asynchronously to leave the API responsive
                executor.submit(self.reconcile_background, txn)
                return txn.state, {"error": "timeout", "status": "in_progress"}

        # If immediate post failed, enter polling phase: poll ledger for idempotent replication until timeout
        # (Note: this code path occurs when `post_transfer` returned failure within the `timeout` window)
        self.logger.warn("txn.post_failed", txn_id=txn.txn_id, reason=result.get("error"))
        while (time.time() - start) < timeout:
            # Poll the ledger for transaction status (idempotent)
            try:
                found = self.ledger_client.get_transaction_status(txn.txn_id)
                if found.get("status") == "posted":
                    txn.state = TransactionState.SUCCESS
                    self.logger.info("txn.post_detected", txn_id=txn.txn_id, ledger_ref=found.get("ledger_ref"))
                    return txn.state, found
            except Exception as e:
                self.logger.warn("ledger.poll.error", txn_id=txn.txn_id, error=str(e))
            time.sleep(0.5)

        # Timeout - keep txn as IN_PROGRESS and schedule background reconciliation
        txn.state = TransactionState.IN_PROGRESS
        self.logger.warn("txn.timeout.in_progress", txn_id=txn.txn_id)
        return txn.state, {"error": "timeout", "status": "in_progress"}

    def reconcile_background(self, txn: Transaction) -> TransactionState:
        # attempted later via background worker: try repeated posting, or confirm final outcome
        # For demo, we'll try a few additional attempts
        self.logger.info("txn.reconciliation.start", txn_id=txn.txn_id)
        for attempt in range(3):
            success, result = self.ledger_adapter.post_transfer(txn.txn_id, txn.debit_account, txn.credit_account, txn.amount)
            if success:
                txn.state = TransactionState.SUCCESS
                self.logger.info("txn.reconciliation.success", txn_id=txn.txn_id, ledger_ref=result.get("ledger_ref"))
                return txn.state
            time.sleep(1 + attempt)
        txn.state = TransactionState.FAILED
        self.logger.error("txn.reconciliation.failed", txn_id=txn.txn_id)
        return txn.state

    def get_transaction(self, txn_id: str) -> dict:
        txn = self.transactions.get(txn_id)
        if not txn:
            return None
        return txn.to_dict()

    def _mask(self, account: str) -> str:
        if not account or len(account) < 4:
            return "***"
        return "***" + account[-4:]
