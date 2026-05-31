"""
Anonymous matchmaking engine.

Keeps a search queue and a bidirectional map of active sessions.
Pure in-memory (sessions are ephemeral) with stats persisted via storage.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Session:
    user_a: int
    user_b: int
    started_at: float = field(default_factory=time.time)
    reports: set[int] = field(default_factory=set)  # reporter ids


class Matchmaker:
    def __init__(self) -> None:
        self._queue: list[int] = []
        self._pairs: dict[int, int] = {}          # user_id -> partner_id
        self._sessions: dict[int, Session] = {}   # user_id -> session (shared with partner)
        self._lock = asyncio.Lock()

    # ---- queue ----
    async def enqueue(self, user_id: int) -> Optional[int]:
        """Add user to queue or pair instantly. Returns partner id if matched."""
        async with self._lock:
            if user_id in self._pairs:
                return self._pairs[user_id]
            if user_id in self._queue:
                return None
            # try match with someone already waiting (not self)
            for candidate in list(self._queue):
                if candidate != user_id:
                    self._queue.remove(candidate)
                    self._pair(user_id, candidate)
                    return candidate
            self._queue.append(user_id)
            return None

    async def leave_queue(self, user_id: int) -> bool:
        async with self._lock:
            if user_id in self._queue:
                self._queue.remove(user_id)
                return True
            return False

    # ---- pairs ----
    def _pair(self, a: int, b: int) -> None:
        self._pairs[a] = b
        self._pairs[b] = a
        sess = Session(user_a=a, user_b=b)
        self._sessions[a] = sess
        self._sessions[b] = sess

    async def disconnect(self, user_id: int) -> Optional[int]:
        """Remove the pairing and return the partner id (if any)."""
        async with self._lock:
            partner = self._pairs.pop(user_id, None)
            if partner is not None:
                self._pairs.pop(partner, None)
                self._sessions.pop(user_id, None)
                self._sessions.pop(partner, None)
            # also clear from queue if present
            if user_id in self._queue:
                self._queue.remove(user_id)
            return partner

    def partner_of(self, user_id: int) -> Optional[int]:
        return self._pairs.get(user_id)

    def session_of(self, user_id: int) -> Optional[Session]:
        return self._sessions.get(user_id)

    def is_searching(self, user_id: int) -> bool:
        return user_id in self._queue

    def is_chatting(self, user_id: int) -> bool:
        return user_id in self._pairs

    # ---- metrics ----
    def queue_size(self) -> int:
        return len(self._queue)

    def active_chats(self) -> int:
        return len(self._pairs) // 2


# global singleton
matchmaker = Matchmaker()
