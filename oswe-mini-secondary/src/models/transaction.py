from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import uuid


class TransactionStatus(str, Enum):
    INITIATED = "initiated"
    PROCESSING = "processing"
    SUCCESS = "successful"
    FAILED = "failed"


@dataclass
class Transaction:
    sender: str
    recipient: str
    amount: float
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    status: TransactionStatus = TransactionStatus.INITIATED
    attempts: int = 0
    metadata: Optional[dict] = field(default_factory=dict)

    def to_safe_dict(self):
        # remove or obfuscate sensitive fields for logging
        return {
            "id": self.id,
            "sender": f"{self.sender[:4]}****",
            "recipient": f"{self.recipient[:4]}****",
            "amount": self.amount,
            "status": self.status,
            "attempts": self.attempts,
        }
