"""In-memory pub/sub bridging runner event streams to SSE clients.

The API background task publishes every event yielded by run_campaign();
each connected SSE client subscribes to its run_id and receives new events
until the run terminates. Past events are replayed from SQLite by the API
layer — the bus only carries live traffic.
"""
from __future__ import annotations

import asyncio
from typing import AsyncIterator


class EventBus:
    def __init__(self) -> None:
        self._subs: dict[str, set[asyncio.Queue]] = {}
        self._lock = asyncio.Lock()

    async def publish(self, run_id: str, event: dict) -> None:
        async with self._lock:
            queues = list(self._subs.get(run_id, ()))
        for q in queues:
            q.put_nowait(event)

    async def subscribe(self, run_id: str) -> AsyncIterator[dict]:
        q: asyncio.Queue = asyncio.Queue()
        async with self._lock:
            self._subs.setdefault(run_id, set()).add(q)
        try:
            while True:
                yield await q.get()
        finally:
            async with self._lock:
                qs = self._subs.get(run_id)
                if qs is not None:
                    qs.discard(q)
                    if not qs:
                        del self._subs[run_id]

    def subscriber_count(self, run_id: str) -> int:
        return len(self._subs.get(run_id, ()))
