import logging
import json
import sys
from datetime import datetime

class StructuredLogger:
    def __init__(self, name=__name__):
        self.logger = logging.getLogger(name)
        handler = logging.StreamHandler(stream=sys.stdout)
        handler.setFormatter(self.JsonFormatter())
        self.logger.addHandler(handler)
        self.logger.setLevel(logging.DEBUG)

    class JsonFormatter(logging.Formatter):
        def format(self, record):
            payload = {
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "level": record.levelname,
                "event": getattr(record, "event", record.getMessage()),
                "message": record.getMessage(),
            }
            # include extra attributes if present
            extra_fields = ["tx_id", "state", "account_from", "account_to", "amount", "details"]
            for f in extra_fields:
                if hasattr(record, f):
                    payload[f] = getattr(record, f)
            return json.dumps(payload)

    def info(self, msg, **kwargs):
        extra = kwargs
        self.logger.info(msg, extra=extra)

    def debug(self, msg, **kwargs):
        extra = kwargs
        self.logger.debug(msg, extra=extra)

    def warning(self, msg, **kwargs):
        extra = kwargs
        self.logger.warning(msg, extra=extra)

    def error(self, msg, **kwargs):
        extra = kwargs
        self.logger.error(msg, extra=extra)


logger = StructuredLogger("transfer")
