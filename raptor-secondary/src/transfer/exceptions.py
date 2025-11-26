class TransferError(Exception):
    """Base exception for transfer errors."""


class InvalidStateTransition(TransferError):
    pass


class LedgerPostError(TransferError):
    def __init__(self, message: str, code: str = "", retriable: bool = False):
        super().__init__(message)
        self.code = code
        self.retriable = retriable


class LedgerTimeoutError(LedgerPostError):
    pass


class LedgerUnavailableError(LedgerPostError):
    pass


class ConcurrencyError(TransferError):
    pass
