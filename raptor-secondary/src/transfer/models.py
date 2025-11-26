import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional


class TransferStatus(str, Enum):
    INITIATED = "initiated"
    PROCESSING = "processing"
    SUCCESS = "success"
    FAILED = "failed"


@dataclass
class TransferRecord:
    id: str
    source_account: str
    destination_account: str
    amount: float
    status: TransferStatus
    ledger_txn_id: Optional[str] = None
    reason: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    correlation_id: Optional[str] = None
    attempt_count: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)
    version: int = 0  # for optimistic concurrency

    def touch(self):
        self.updated_at = datetime.utcnow()


def new_transfer_id() -> str:
    return str(uuid.uuid4())
