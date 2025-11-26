import queue
from typing import Optional

from .services import TransferService


class TransferQueue:
    def __init__(self):
        self._q = queue.Queue()

    def enqueue(self, transfer_id: str):
        self._q.put(transfer_id)

    def run_once(self, service: TransferService) -> Optional[str]:
        try:
            transfer_id = self._q.get_nowait()
        except queue.Empty:
            return None
        service.process_transfer(transfer_id)
        self._q.task_done()
        return transfer_id

    def drain(self, service: TransferService):
        while True:
            nxt = self.run_once(service)
            if nxt is None:
                break
