from typing import Optional

from . import state_machine
from .audit import get_audit_logger
from .exceptions import LedgerPostError, LedgerTimeoutError, LedgerUnavailableError
from .ledger_adapter import LedgerAdapter, LedgerPostResult
from .models import TransferRecord, TransferStatus, new_transfer_id
from .storage import InMemoryTransferRepository


class TransferService:
    def __init__(
        self,
        repository: Optional[InMemoryTransferRepository] = None,
        ledger_adapter: Optional[LedgerAdapter] = None,
        max_retries: int = 3,
        backoff_base: float = 0.0,
        audit_log_path: Optional[str] = None,
    ):
        self.repo = repository or InMemoryTransferRepository()
        self.ledger_adapter = ledger_adapter
        self.audit = get_audit_logger(log_path=audit_log_path)
        self.max_retries = max_retries
        self.backoff_base = backoff_base

    def create_transfer(
        self,
        source_account: str,
        destination_account: str,
        amount: float,
        metadata: Optional[dict] = None,
        correlation_id: Optional[str] = None,
    ) -> TransferRecord:
        rec = TransferRecord(
            id=new_transfer_id(),
            source_account=source_account,
            destination_account=destination_account,
            amount=amount,
            status=TransferStatus.INITIATED,
            metadata=metadata or {},
            correlation_id=correlation_id,
        )
        self.repo.create(rec)
        self.audit.log_event(
            event="transfer_initiated",
            txn_id=rec.id,
            state=rec.status.value,
            details={"amount": amount, "destination_last4": destination_account[-4:], "source_last4": source_account[-4:]},
            correlation_id=correlation_id,
        )
        return rec

    def process_transfer(self, transfer_id: str) -> TransferRecord:
        rec = self.repo.get(transfer_id)
        if not rec:
            raise KeyError(f"Transfer {transfer_id} not found")
        if rec.status == TransferStatus.INITIATED:
            state_machine.mark_processing(rec)
            self.repo.update(rec)
            self.audit.log_event(
                event="transfer_processing_started",
                txn_id=rec.id,
                state=rec.status.value,
                details={"attempt": rec.attempt_count + 1},
                correlation_id=rec.correlation_id,
            )
        elif rec.status in (TransferStatus.SUCCESS, TransferStatus.FAILED):
            # Idempotent re-processing - already terminal
            return rec

        # Retry loop
        import time

        last_error: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            rec = self.repo.get(transfer_id)
            assert rec is not None
            rec.attempt_count = attempt
            self.repo.update(rec)

            self.audit.log_event(
                event="ledger_post_attempt",
                txn_id=rec.id,
                state=rec.status.value,
                details={"attempt": rec.attempt_count},
                correlation_id=rec.correlation_id,
            )

            if not self.ledger_adapter:
                last_error = LedgerUnavailableError("No ledger adapter configured", retriable=True)
                break

            try:
                result: LedgerPostResult = self.ledger_adapter.post_transfer(rec)
            except (LedgerTimeoutError, LedgerUnavailableError) as e:
                last_error = e
                self.audit.log_event(
                    event="ledger_post_failed",
                    txn_id=rec.id,
                    state=rec.status.value,
                    details={"attempt": rec.attempt_count, "error_code": getattr(e, "code", None)},
                    error={"message": str(e)},
                    correlation_id=rec.correlation_id,
                )
                # If more retries remain, backoff then retry
                if attempt < self.max_retries and getattr(e, "retriable", True):
                    if self.backoff_base > 0.0:
                        time.sleep(self.backoff_base * (2 ** (attempt - 1)))
                    continue
                break

            if result.success:
                if result.ledger_txn_id is None:
                    last_error = LedgerPostError(
                        message="Ledger returned success without ledger_txn_id",
                        code="MISSING_LEDGER_TXN_ID",
                        retriable=False,
                    )
                    break

                state_machine.mark_success(rec, result.ledger_txn_id)
                self.repo.update(rec)
                self.audit.log_event(
                    event="transfer_posted",
                    txn_id=rec.id,
                    state=rec.status.value,
                    details={
                        "ledger_txn_id": result.ledger_txn_id,
                        "attempt": rec.attempt_count,
                    },
                    correlation_id=rec.correlation_id,
                )
                return rec

            # Non-successful result
            err = LedgerPostError(
                message=result.error_message or "Unknown ledger error",
                code=result.error_code or "UNKNOWN",
                retriable=result.retriable,
            )
            last_error = err

            self.audit.log_event(
                event="ledger_post_failed",
                txn_id=rec.id,
                state=rec.status.value,
                details={"attempt": rec.attempt_count, "error_code": err.code},
                error={"message": err.args[0]},
                correlation_id=rec.correlation_id,
            )

            if not err.retriable or attempt >= self.max_retries:
                break
            if self.backoff_base > 0.0:
                time.sleep(self.backoff_base * (2 ** (attempt - 1)))

        # If we exhausted retries or hit non-retriable error
        rec = self.repo.get(transfer_id)
        assert rec is not None  # for type checkers
        reason = last_error.args[0] if last_error else "Retry limit exceeded"
        state_machine.mark_failed(rec, reason=reason)
        self.repo.update(rec)
        self.audit.log_event(
            event="transfer_failed",
            txn_id=rec.id,
            state=rec.status.value,
            details={"attempts": rec.attempt_count},
            error={"message": reason, "code": getattr(last_error, "code", None)},
            correlation_id=rec.correlation_id,
        )
        # Trigger compensation/rollback hook
        self._compensate(rec)
        return rec

    def _compensate(self, rec: TransferRecord):
        # Placeholder for compensation logic (e.g., release holds).
        self.audit.log_event(
            event="compensation_triggered",
            txn_id=rec.id,
            state=rec.status.value,
            details={"reason": rec.reason},
            correlation_id=rec.correlation_id,
        )

    def get_status(self, transfer_id: str) -> TransferStatus:
        rec = self.repo.get(transfer_id)
        if not rec:
            raise KeyError(f"Transfer {transfer_id} not found")
        return rec.status

    def get_transfer(self, transfer_id: str) -> TransferRecord:
        rec = self.repo.get(transfer_id)
        if not rec:
            raise KeyError(f"Transfer {transfer_id} not found")
        return rec
