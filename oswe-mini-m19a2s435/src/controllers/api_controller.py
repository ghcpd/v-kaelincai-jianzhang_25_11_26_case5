from src.service.transfer_service import TransferService
from src.adapters.ledger_adapter import LedgerAdapter
from mocks.mock_ledger_service import mock_ledger

# For demonstration, a simple API controller that sits on top of the transfer service.
class APIController:
    def __init__(self):
        ledger_adapter = LedgerAdapter(mock_ledger)
        self.service = TransferService(ledger_adapter, mock_ledger)

    def initiate_transfer(self, debit_account, credit_account, amount, block_until_posted=True, timeout=5.0):
        txn = self.service.create_transfer(debit_account, credit_account, amount)
        if block_until_posted:
            state, result = self.service.post_transfer_with_confirmation(txn, timeout=timeout)
            return {"txn_id": txn.txn_id, "state": state.value, "result": result}
        else:
            # Fire-and-forget.
            # Not recommended: leads to false success unless we return IN_PROGRESS and only show success when reconciled
            import threading
            threading.Thread(target=self.service.reconcile_background, args=(txn,)).start()
            return {"txn_id": txn.txn_id, "state": txn.state.value}

    def get_status(self, txn_id):
        return self.service.get_transaction(txn_id)


if __name__ == "__main__":
    api = APIController()
    print(api.initiate_transfer("1000-1111-2222-3333", "2000-1111-2222-3333", 50.0))
