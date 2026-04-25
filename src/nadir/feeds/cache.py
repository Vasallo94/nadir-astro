"""In-memory TTL cache decorator for async feed functions.

Per ADR-0001: opt-in, in-memory only, no disk persistence. Each decorated
function owns its own cache; all caches can be cleared in bulk via
``clear_all_caches`` (used by tests to isolate runs).

Cache key:
    ``(args, tuple(sorted(kwargs.items())))``

All argument values must be hashable. This includes the ``client`` kwarg that
feeds typically expose: ``httpx.AsyncClient`` is hashable by identity, so
passing ``None`` (the default) yields a stable key while passing a fresh
client per call (as tests do) effectively bypasses caching.
"""

from __future__ import annotations

import asyncio
import functools
from collections.abc import Callable, Coroutine, Hashable
from time import monotonic
from typing import Any, ParamSpec, TypeVar

P = ParamSpec("P")
T = TypeVar("T")

_AsyncCallable = Callable[P, Coroutine[Any, Any, T]]
_CacheEntry = tuple[float, object]  # (expires_at_monotonic, value)
_CACHES: list[dict[Hashable, _CacheEntry]] = []


def ttl_cached(
    seconds: float,
) -> Callable[[_AsyncCallable[P, T]], _AsyncCallable[P, T]]:
    """Cache the decorated async function's return value for ``seconds``.

    Args:
        seconds: Positive TTL in seconds. Must be > 0.

    Returns:
        A decorator that wraps an async function in a TTL cache.

    Raises:
        ValueError: If ``seconds`` is not positive.
    """
    if seconds <= 0:
        raise ValueError("seconds must be positive")

    def decorator(fn: _AsyncCallable[P, T]) -> _AsyncCallable[P, T]:
        cache: dict[Hashable, _CacheEntry] = {}
        lock = asyncio.Lock()
        _CACHES.append(cache)

        @functools.wraps(fn)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            key: Hashable = (args, tuple(sorted(kwargs.items())))
            async with lock:
                entry = cache.get(key)
                now = monotonic()
                if entry is not None and entry[0] > now:
                    # mypy: entry[1] is object; caller contract is T.
                    return entry[1]  # type: ignore[return-value]
                value = await fn(*args, **kwargs)
                cache[key] = (now + seconds, value)
                return value

        return wrapper

    return decorator


def clear_all_caches() -> None:
    """Drop every entry from every TTL cache registered via ``ttl_cached``.

    Intended for test isolation. Safe to call at any time; the next call to
    each cached function will re-fetch.
    """
    for cache in _CACHES:
        cache.clear()
