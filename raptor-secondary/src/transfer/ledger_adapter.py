import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

from .models import TransferRecord


@dataclass
class LedgerPostResult:
    success: bool
    ledger_txn_id: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    retriable: bool = False


class LedgerAdapter(ABC):
    @abstractmethod
    def post_transfer(self, transfer: TransferRecord) -> LedgerPostResult:
        """Post transfer to ledger. Should block until success/failure or raise timeout/unavailable."""
        ...


class MockLedgerAdapter(LedgerAdapter):
    """
    Adapter that delegates to a provided mock ledger service object. The service must implement
    `post_transfer(transfer)` returning a LedgerPostResult-like object.
    """

    def __init__(self, service):
        self.service = service

    def post_transfer(self, transfer: TransferRecord) -> LedgerPostResult:
        result = self.service.post_transfer(transfer)
        # Ensure return is LedgerPostResult
        if isinstance(result, LedgerPostResult):
            return result
        return LedgerPostResult(**result)


class NoopLedgerAdapter(LedgerAdapter):
    """A stub adapter that always succeeds (for smoke tests)."""

    def post_transfer(self, transfer: TransferRecord) -> LedgerPostResult:
        return LedgerPostResult(success=True, ledger_txn_id=str(uuid.uuid4()))
