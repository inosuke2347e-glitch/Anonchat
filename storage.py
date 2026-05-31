"""
Async-safe JSON storage with atomic writes and corruption recovery.
Each "store" is a single JSON file mapped to a dict.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
from typing import Any

from config import CONFIG

_LOCKS: dict[str, asyncio.Lock] = {}
_CACHE: dict[str, dict] = {}


def _path(name: str) -> str:
    os.makedirs(CONFIG["DATA_DIR"], exist_ok=True)
    return os.path.join(CONFIG["DATA_DIR"], f"{name}.json")


def _lock(name: str) -> asyncio.Lock:
    if name not in _LOCKS:
        _LOCKS[name] = asyncio.Lock()
    return _LOCKS[name]


def _read_sync(name: str) -> dict:
    path = _path(name)
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        # Corruption — back up and start fresh
        try:
            shutil.copy(path, path + ".corrupt")
        except OSError:
            pass
        return {}


def _write_sync(name: str, data: dict) -> None:
    path = _path(name)
    tmp_fd, tmp_path = tempfile.mkstemp(prefix=f".{name}.", dir=CONFIG["DATA_DIR"])
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise


async def load(name: str) -> dict:
    if name in _CACHE:
        return _CACHE[name]
    async with _lock(name):
        if name not in _CACHE:
            _CACHE[name] = await asyncio.to_thread(_read_sync, name)
    return _CACHE[name]


async def save(name: str) -> None:
    async with _lock(name):
        data = _CACHE.get(name, {})
        await asyncio.to_thread(_write_sync, name, data)


async def update(name: str, mutator) -> Any:
    """Mutate-and-save helper. `mutator(data) -> result`."""
    data = await load(name)
    result = mutator(data)
    await save(name)
    return result


# Preload all stores at startup
STORES = ["users", "profiles", "reports", "mutes", "stats", "sessions"]


async def init_all() -> None:
    for s in STORES:
        await load(s)


async def flush_all() -> None:
    for s in STORES:
        await save(s)
