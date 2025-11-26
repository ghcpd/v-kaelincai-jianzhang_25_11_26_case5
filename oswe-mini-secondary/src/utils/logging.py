import json
import logging
from typing import Any, Dict

LOG = logging.getLogger("transfer_service")
handler = logging.StreamHandler()
formatter = logging.Formatter('%(message)s')
handler.setFormatter(formatter)
LOG.addHandler(handler)
LOG.setLevel(logging.DEBUG)


def structured_log(level: str, tx_id: str, message: str, payload: Dict[str, Any] = None):
    entry = {
        "tx_id": tx_id,
        "level": level,
        "message": message,
        "payload": payload or {},
    }
    LOG.log(getattr(logging, level.upper(), logging.INFO), json.dumps(entry))
