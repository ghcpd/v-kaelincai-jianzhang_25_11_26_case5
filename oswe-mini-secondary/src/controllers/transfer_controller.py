from ..models.transaction import Transaction
from ..service.transfer_service import TransferService
from ..utils.logging import structured_log


class TransferController:
    """Controller endpoint-like class that acts on client requests.

    The controller enforces: only return success to caller when ledger confirms both legs.
    """

    def __init__(self, ledger_client):
        self.service = TransferService(ledger_client)

    def confirm_transfer(self, sender: str, recipient: str, amount: float):
        tx = Transaction(sender=sender, recipient=recipient, amount=amount)
        structured_log("info", tx.id, "request_received", tx.to_safe_dict())

        try:
            finalized_tx = self.service.execute_transfer(tx)
            # Only safe to return success when final state is SUCCESS
            if finalized_tx.status == tx.status.SUCCESS:
                structured_log("info", tx.id, "ack_success", {"status": str(finalized_tx.status)})
                return {"status": "success", "tx_id": tx.id}
            else:
                structured_log("warn", tx.id, "ack_failure_status", {"status": str(finalized_tx.status)})
                return {"status": "failed", "tx_id": tx.id}
        except Exception as ex:
            structured_log("error", tx.id, "transfer_error", {"error": str(ex)})
            return {"status": "failed", "tx_id": tx.id, "reason": str(ex)}
