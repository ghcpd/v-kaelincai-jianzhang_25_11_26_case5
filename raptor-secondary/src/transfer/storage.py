from threading import Lock
from typing import Dict, Optional

from .exceptions import ConcurrencyError
from .models import TransferRecord


class InMemoryTransferRepository:
    """Simple in-memory repository with optimistic locking."""

    def __init__(self):
        self._records: Dict[str, TransferRecord] = {}
        self._lock = Lock()

    def create(self, record: TransferRecord):
        with self._lock:
            self._records[record.id] = record
            return record

    def get(self, record_id: str) -> Optional[TransferRecord]:
        with self._lock:
            rec = self._records.get(record_id)
            if rec:
                # return a shallow copy to simulate detached entity
                import copy
                return copy.copy(rec)
            return None

    def update(self, record: TransferRecord):
        with self._lock:
            current = self._records.get(record.id)
            if current is None:
                raise KeyError(record.id)
            if current.version != record.version:
                raise ConcurrencyError(
                    f"Version mismatch for {record.id} (expected {current.version}, got {record.version})"
                )
            # optimistic lock passes; bump version for next writer
            record.version = current.version + 1
            import copy
            self._records[record.id] = copy.copy(record)
            return record

    def list_all(self):
        with self._lock:
            return list(self._records.values())

    def clear(self):
        with self._lock:
            self._records.clear()
