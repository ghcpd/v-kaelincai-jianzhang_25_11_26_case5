from typing import Dict, Any
from mocks.mock_ledger_service import ledger
from src.logger import logger

class LedgerAdapter:
    def __init__(self, ledger_service=ledger):
        self.ledger = ledger_service

    def post(self, tx_id: str, account: str, amount: float, operation: str) -> Dict[str, Any]:
        # Wrap the ledger service and hide sensitive info in logs
        logger.debug("Adapter posting to ledger", tx_id=tx_id, details={"operation": operation})
        return self.ledger.post(tx_id, account, amount, operation)

ledger_adapter = LedgerAdapter()
