import json
import logging
import os
from datetime import datetime
from typing import Any, Dict, Optional


def get_default_log_path() -> str:
    return os.getenv("TRANSFER_AUDIT_LOG", os.path.join(os.getcwd(), "logs", "transfer_audit.log"))


def _ensure_log_dir(path: str):
    directory = os.path.dirname(path)
    if directory and not os.path.exists(directory):
        os.makedirs(directory, exist_ok=True)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.utcfromtimestamp(record.created).isoformat() + "Z",
            "level": record.levelname.lower(),
            "event": getattr(record, "event", record.getMessage()),
            "txn_id": getattr(record, "txn_id", None),
            "correlation_id": getattr(record, "correlation_id", None),
            "state": getattr(record, "state", None),
            "action": getattr(record, "action", None),
            "details": getattr(record, "details", None),
            "error": getattr(record, "error", None),
        }
        return json.dumps(payload)


class AuditLogger:
    def __init__(self, log_path: Optional[str] = None):
        if log_path is None:
            log_path = get_default_log_path()
        _ensure_log_dir(log_path)
        self.logger = logging.getLogger("transfer_audit")
        # Clear existing handlers to allow log_path changes
        if self.logger.handlers:
            for h in list(self.logger.handlers):
                self.logger.removeHandler(h)
                try:
                    h.close()
                except Exception:
                    pass
        handler = logging.FileHandler(log_path)
        handler.setFormatter(JsonFormatter())
        self.logger.addHandler(handler)
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False

    def log_event(
        self,
        event: str,
        txn_id: str,
        state: Optional[str] = None,
        action: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        error: Optional[Dict[str, Any]] = None,
        level: int = logging.INFO,
        correlation_id: Optional[str] = None,
    ):
        extra = {
            "event": event,
            "txn_id": txn_id,
            "state": state,
            "action": action,
            "details": details,
            "error": error,
            "correlation_id": correlation_id,
        }
        self.logger.log(level, event, extra=extra)


# Singleton-like default audit logger
_audit_logger: Optional[AuditLogger] = None


def get_audit_logger(log_path: Optional[str] = None, reset: bool = False) -> AuditLogger:
    global _audit_logger
    if reset or _audit_logger is None or log_path is not None:
        _audit_logger = AuditLogger(log_path=log_path)
    return _audit_logger
