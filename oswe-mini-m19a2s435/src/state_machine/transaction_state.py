from enum import Enum

class TransactionState(Enum):
    INITIATED = "initiated"
    PROCESSING = "processing"
    SUCCESS = "success"
    FAILED = "failed"
    IN_PROGRESS = "in_progress"  # used where acknowledgement is delayed


class Transaction:
    def __init__(self, txn_id, debit_account, credit_account, amount):
        self.txn_id = txn_id
        self.debit_account = debit_account
        self.credit_account = credit_account
        self.amount = amount
        self.state = TransactionState.INITIATED
        self.attempts = 0
        self.error = None

    def to_dict(self):
        return {
            "txn_id": self.txn_id,
            "debit_account": self.debit_account,
            "credit_account": self.credit_account,
            "amount": self.amount,
            "state": self.state.value,
            "attempts": self.attempts,
            "error": self.error,
        }
