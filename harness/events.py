"""Ordered event replay and thread-safe WebSocket delivery."""

import asyncio
from collections import deque
from threading import Lock


class Events:
    def __init__(self, history_limit=10000):
        self.history = deque(maxlen=history_limit)
        self._sequence = 0
        self._lock = Lock()
        self._subscribers = {}

    def emit(self, kind, **payload):
        with self._lock:
            if kind == "RUN_START":
                self.history.clear()
            self._sequence += 1
            event = {"id": self._sequence, "type": kind, **payload}
            self.history.append(event)
            for queue, loop in self._subscribers.items():
                loop.call_soon_threadsafe(queue.put_nowait, event)
            return event

    def subscribe(self):
        queue = asyncio.Queue()
        with self._lock:
            for event in self.history:
                queue.put_nowait(event)
            self._subscribers[queue] = asyncio.get_running_loop()
        return queue

    def unsubscribe(self, queue):
        with self._lock:
            self._subscribers.pop(queue, None)
