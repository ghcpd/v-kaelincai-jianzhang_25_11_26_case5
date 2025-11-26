from ..models.transaction import Transaction, TransactionStatus
from ..adapters.ledger_adapter import LedgerAdapter, LedgerError
from ..utils.logging import structured_log
from ..errors import TransferError
import time


class TransferService:
    """Service that manages the transfer flow and only returns success when both legs are confirmed.

    Simplified design for the exercise: perform debit then credit with retries and an auditable state change.
    If credit fails after debit succeeded, attempt compensation (rollback debit). If compensation fails, mark for reconciliation.
    """

    def __init__(self, ledger_client, max_retries: int = 3, retry_interval: float = 0.1):
        self.adapter = LedgerAdapter(ledger_client, max_retries=max_retries, retry_interval=retry_interval)

    def execute_transfer(self, tx: Transaction, wait_for_confirmation: bool = True) -> Transaction:
        structured_log("info", tx.id, "transfer_initiated", tx.to_safe_dict())
        tx.status = TransactionStatus.PROCESSING

        # Perform debit then credit, with retry handled by adapter
        try:
            tx.attempts += 1
            structured_log("info", tx.id, "posting_debit_attempt", {"attempt": tx.attempts})
            ok, resp = self.adapter.post("debit", tx.sender, tx.amount, tx.id)
            # Ensure the ledger returned a definitive posted status. Treat partials as failures.
            if not resp or resp.get("status") != "posted":
                structured_log("error", tx.id, "debit_non_posted", {"ledger_response": resp})
                raise LedgerError("Debit did not return a definitive posted status")
            structured_log("info", tx.id, "debit_posted", {"ledger_response": resp})
        except LedgerError as ex:
            tx.status = TransactionStatus.FAILED
            structured_log("error", tx.id, "debit_failed", {"error": str(ex)})
            raise TransferError("Debit failed; transfer aborted")

        # Credit
        try:
            tx.attempts += 1
            structured_log("info", tx.id, "posting_credit_attempt", {"attempt": tx.attempts})
            ok, resp = self.adapter.post("credit", tx.recipient, tx.amount, tx.id)
            if not resp or resp.get("status") != "posted":
                structured_log("error", tx.id, "credit_non_posted", {"ledger_response": resp})
                raise LedgerError("Credit did not return a definitive posted status")
            structured_log("info", tx.id, "credit_posted", {"ledger_response": resp})
            tx.status = TransactionStatus.SUCCESS
            structured_log("info", tx.id, "transfer_successful", tx.to_safe_dict())
            return tx
        except LedgerError as ex:
            structured_log("warn", tx.id, "credit_failed_try_compensate", {"error": str(ex)})
            # attempt to compensate debit
            try:
                structured_log("info", tx.id, "compensating_debit", {})
                ok, resp = self.adapter.post("credit", tx.sender, tx.amount, f"compensate-{tx.id}")
                structured_log("info", tx.id, "compensation_success", {"ledger_response": resp})
                tx.status = TransactionStatus.FAILED
                raise TransferError("Credit failed; compensated debit and marked failed")
            except LedgerError as comp_ex:
                # Compensation failed — now we must mark for reconciliation
                tx.status = TransactionStatus.FAILED
                structured_log("error", tx.id, "compensation_failed", {"error": str(comp_ex)})
                # raise and leave direction to reconciliation tooling
                raise TransferError("Credit failed and compensation failed; human reconciliation required")
