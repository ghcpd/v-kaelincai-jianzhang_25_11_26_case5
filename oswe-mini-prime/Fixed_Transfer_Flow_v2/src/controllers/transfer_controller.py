from src.services.transfer_service import transfer_service
from src.logger import logger


def submit_transfer(account_from: str, account_to: str, amount: float, fast_ack: bool=False, tx_id: str = None):
    """
    API simulation function to submit a transfer.
    Returns dict with tx_id, status and detail.
    """
    logger.info("API submit transfer called", account_from=account_from, account_to=account_to, amount=amount)
    resp = transfer_service.create_transfer(account_from, account_to, amount, fast_ack=fast_ack, tx_id=tx_id)
    return resp
