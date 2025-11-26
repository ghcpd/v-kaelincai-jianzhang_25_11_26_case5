import uuid
from typing import Dict

from transfer.exceptions import LedgerTimeoutError, LedgerUnavailableError
from transfer.ledger_adapter import LedgerPostResult
from transfer.models import TransferRecord


class MockLedgerService:
    """Simulated core ledger with controllable scenarios via transfer.metadata['scenario'].

    Supported scenarios:
    - 'success' (default): always succeeds.
    - 'insufficient_funds': fails with non-retriable error.
    - 'network_flake': first attempt times out (retriable), subsequent succeeds.
    - 'permanent_timeout': always times out (retriable).
    - 'unavailable': raises LedgerUnavailableError (retriable).
    """

    def __init__(self):
        self._attempts: Dict[str, int] = {}

    def post_transfer(self, transfer: TransferRecord) -> LedgerPostResult:
        scenario = transfer.metadata.get("scenario", "success") if transfer.metadata else "success"
        attempt = self._attempts.get(transfer.id, 0) + 1
        self._attempts[transfer.id] = attempt

        if scenario == "success":
            return LedgerPostResult(success=True, ledger_txn_id=str(uuid.uuid4()))

        if scenario == "insufficient_funds":
            return LedgerPostResult(
                success=False,
                error_code="INSUFFICIENT_FUNDS",
                error_message="Insufficient funds",
                retriable=False,
            )

        if scenario == "network_flake":
            if attempt == 1:
                raise LedgerTimeoutError("Ledger timeout", code="TIMEOUT", retriable=True)
            return LedgerPostResult(success=True, ledger_txn_id=str(uuid.uuid4()))

        if scenario == "permanent_timeout":
            raise LedgerTimeoutError("Ledger timeout", code="TIMEOUT", retriable=True)

        if scenario == "unavailable":
            raise LedgerUnavailableError("Ledger unavailable", code="UNAVAILABLE", retriable=True)

        # Default fallback
        return LedgerPostResult(success=True, ledger_txn_id=str(uuid.uuid4()))
