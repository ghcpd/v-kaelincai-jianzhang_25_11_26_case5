from typing import Dict

from .models import TransferRecord, TransferStatus
from .exceptions import InvalidStateTransition


# Allowed transitions map
_ALLOWED_TRANSITIONS: Dict[TransferStatus, set] = {
    TransferStatus.INITIATED: {TransferStatus.PROCESSING, TransferStatus.FAILED},
    TransferStatus.PROCESSING: {TransferStatus.SUCCESS, TransferStatus.FAILED},
    TransferStatus.SUCCESS: set(),
    TransferStatus.FAILED: set(),
}


def transition(record: TransferRecord, to_status: TransferStatus, reason: str = None):
    if to_status not in _ALLOWED_TRANSITIONS.get(record.status, set()):
        raise InvalidStateTransition(f"Cannot transition from {record.status} to {to_status}")
    record.status = to_status
    record.reason = reason
    record.touch()


def mark_processing(record: TransferRecord):
    transition(record, TransferStatus.PROCESSING)


def mark_success(record: TransferRecord, ledger_txn_id: str):
    record.ledger_txn_id = ledger_txn_id
    transition(record, TransferStatus.SUCCESS)


def mark_failed(record: TransferRecord, reason: str):
    transition(record, TransferStatus.FAILED, reason=reason)
