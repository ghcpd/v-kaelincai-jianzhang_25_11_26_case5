import json
import logging
import sys
from datetime import datetime

# Structured logger helper
class StructuredLogger:
    def __init__(self, service_name="transfer_service"):
        self.service_name = service_name
        self.logger = logging.getLogger(service_name)
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter('%(message)s')
        handler.setFormatter(formatter)
        if not self.logger.handlers:
            self.logger.addHandler(handler)
        self.logger.setLevel(logging.INFO)

    def _emit(self, level, message, **context):
        payload = {"service": self.service_name, "level": level, "message": message}
        payload.update(context)
        payload["timestamp"] = datetime.utcnow().isoformat() + "Z"
        self.logger.log(getattr(logging, level.upper()), json.dumps(payload))

    def info(self, message, **context):
        self._emit("info", message, **context)

    def warn(self, message, **context):
        self._emit("warning", message, **context)

    def error(self, message, **context):
        self._emit("error", message, **context)
