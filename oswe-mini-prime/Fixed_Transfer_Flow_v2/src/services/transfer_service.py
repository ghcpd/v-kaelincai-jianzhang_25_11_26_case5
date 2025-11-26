"""
Transfer Service implementing the state machine and orchestration for debit/credit with ledger.
The service ensures that success is only returned after both debit and credit are confirmed in the ledger (unless configured to mimic a broken mode).
"""
import uuid
import time
import threading
from typing import Dict, Any, Optional
from enum import Enum
from datetime import datetime

from mocks.mock_ledger_service import Behavior
from src.adapters.ledger_adapter import ledger_adapter
from src.logger import logger

class TxState(Enum):
    INITIATED = "initiated"
    PROCESSING = "processing"
    SUCCESS = "success"
    FAILED = "failed"

class TransferService:
    def __init__(self, retry_count=3, retry_delay=0.5):
        self.transactions: Dict[str, Dict[str, Any]] = {}
        self.retry_count = retry_count
        self.retry_delay = retry_delay
        self.lock = threading.Lock()

    def new_tx_id(self) -> str:
        return str(uuid.uuid4())

    def create_transfer(self, account_from: str, account_to: str, amount: float, fast_ack=False, tx_id: Optional[str] = None) -> Dict[str, Any]:
        tx_id = tx_id or self.new_tx_id()
        tx = {
            "tx_id": tx_id,
            "account_from": account_from,
            "account_to": account_to,
            "amount": amount,
            "state": TxState.INITIATED.value,
            "created_at": datetime.utcnow().isoformat() + "Z",
            "logs": []
        }
        with self.lock:
            self.transactions[tx_id] = tx

        logger.info("Transfer initiated", tx_id=tx_id, state=tx['state'], account_from=account_from, account_to=account_to, amount=amount)

        if fast_ack:
            # Simulate broken behavior: schedule posting async and return success prematurely
            threading.Thread(target=self._orchestrate_transfer, args=(tx_id,), daemon=True).start()
            # Return false success; the fix is to prevent this behavior in real service
            logger.warning("Returning fast ack (broken behavior) before ledger confirmation", tx_id=tx_id, state=tx['state'])
            return {"tx_id": tx_id, "status": "SUCCESS", "detail": "fast_ack returned (simulated broken mode)"}

        # Normal path: orchestrate synchronously and return result only after posting complete
        success, detail = self._orchestrate_transfer(tx_id)
        return {"tx_id": tx_id, "status": "SUCCESS" if success else "FAILED", "detail": detail}

    def get_transaction(self, tx_id: str):
        return self.transactions.get(tx_id)

    def _orchestrate_transfer(self, tx_id: str) -> tuple[bool, str]:
        tx = self.transactions.get(tx_id)
        if not tx:
            return False, "tx not found"

        self._set_state(tx_id, TxState.PROCESSING)

        # Attempt debit
        debit_ok, debit_detail = self._attempt_post(tx_id, tx['account_from'], tx['amount'], 'debit')
        if not debit_ok:
            self._set_state(tx_id, TxState.FAILED)
            logger.error("Debit failed; aborting transfer", tx_id=tx_id, state=tx['state'], details=debit_detail)
            return False, f"debit failed: {debit_detail}"

        # Attempt credit
        credit_ok, credit_detail = self._attempt_post(tx_id, tx['account_to'], tx['amount'], 'credit')
        if not credit_ok:
            # Compensation: try to refund debit
            logger.warning("Credit failed, attempting compensation by re-crediting source", tx_id=tx_id, state=tx['state'], details=credit_detail)
            refund_ok, refund_detail = self._attempt_post(tx_id, tx['account_from'], tx['amount'], 'credit')
            if refund_ok:
                logger.info("Compensation (refund) succeeded", tx_id=tx_id, state=tx['state'])
                self._set_state(tx_id, TxState.FAILED)
                return False, f"credit failed, refunded: {refund_detail}"
            else:
                logger.error("Compensation failed, requires operator intervention", tx_id=tx_id, state=tx['state'], details=refund_detail)
                self._set_state(tx_id, TxState.FAILED)
                return False, f"credit failed and refund failed: {refund_detail}"

        # Both succeeded
        self._set_state(tx_id, TxState.SUCCESS)
        logger.info("Transfer completed successfully", tx_id=tx_id, state=tx['state'])
        return True, "posted"

    def _attempt_post(self, tx_id: str, account: str, amount: float, op: str):
        # Retry logic for transient failures
        attempts = 0
        last_detail = None
        while attempts < self.retry_count:
            attempts += 1
            resp = ledger_adapter.post(tx_id, account, amount, op)
            last_detail = resp['detail']
            if resp['success']:
                logger.debug("Ledger post succeeded", tx_id=tx_id, state=self.transactions[tx_id]['state'], details={"op": op, "account": account})
                return True, resp['detail']
            # if transient network error, retry
            if resp['detail'] == "network error":
                logger.warning("Transient network error, retrying", tx_id=tx_id, state=self.transactions[tx_id]['state'], details={"attempts": attempts, "op": op})
                time.sleep(self.retry_delay * attempts)
                continue
            # other failures treated as definitive
            logger.error("Non-retryable ledger error", tx_id=tx_id, state=self.transactions[tx_id]['state'], details={"op": op, "detail": resp['detail']})
            return False, resp['detail']
        # exhausted retries
        logger.error("Exhausted retries posting to ledger", tx_id=tx_id, state=self.transactions[tx_id]['state'], details={"last_detail": last_detail})
        return False, last_detail

    def _set_state(self, tx_id: str, state: TxState):
        with self.lock:
            if tx_id in self.transactions:
                self.transactions[tx_id]['state'] = state.value
                self.transactions[tx_id]['updated_at'] = datetime.utcnow().isoformat() + "Z"


# Singleton
transfer_service = TransferService()
