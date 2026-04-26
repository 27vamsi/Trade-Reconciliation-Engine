import asyncio
import json
from collections.abc import AsyncIterator


class EventBroadcaster:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[str]] = set()

    async def publish(self, event: dict) -> None:
        payload = json.dumps(event, default=str)
        for subscriber in list(self._subscribers):
            if subscriber.full():
                try:
                    subscriber.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            await subscriber.put(payload)

    async def subscribe(self) -> AsyncIterator[str]:
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=500)
        self._subscribers.add(queue)
        try:
            while True:
                payload = await queue.get()
                yield payload
        finally:
            self._subscribers.discard(queue)
