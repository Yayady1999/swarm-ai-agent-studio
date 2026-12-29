from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any, Dict, Set

from fastapi import WebSocket


class ExecutionEventBus:
    """In-memory pub/sub bus broadcasting live task execution events to WebSockets.

    For multi-replica deployments, swap internal fan-out with Redis Pub/Sub via REDIS_URL.
    """

    def __init__(self) -> None:
        self._task_clients: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._global_clients: Dict[str, Set[WebSocket]] = defaultdict(set)  # user_id -> sockets
        self._lock = asyncio.Lock()

    async def subscribe_task(self, task_id: str, ws: WebSocket) -> None:
        async with self._lock:
            self._task_clients[task_id].add(ws)

    async def unsubscribe_task(self, task_id: str, ws: WebSocket) -> None:
        async with self._lock:
            self._task_clients[task_id].discard(ws)
            if not self._task_clients[task_id]:
                self._task_clients.pop(task_id, None)

    async def subscribe_user(self, user_id: str, ws: WebSocket) -> None:
        async with self._lock:
            self._global_clients[user_id].add(ws)

    async def unsubscribe_user(self, user_id: str, ws: WebSocket) -> None:
        async with self._lock:
            self._global_clients[user_id].discard(ws)
            if not self._global_clients[user_id]:
                self._global_clients.pop(user_id, None)

    async def publish(self, task_id: str, user_id: str, event: Dict[str, Any]) -> None:
        payload = {"task_id": task_id, **event}
        async with self._lock:
            sockets = list(self._task_clients.get(task_id, set()) | self._global_clients.get(user_id, set()))
        dead = []
        for ws in sockets:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._task_clients.get(task_id, set()).discard(ws)
                    self._global_clients.get(user_id, set()).discard(ws)


event_bus = ExecutionEventBus()
