"""Tests for nadir.feeds.cache."""

from __future__ import annotations

import asyncio

import pytest

from nadir.feeds.cache import clear_all_caches, ttl_cached


class TestTtlCached:
    async def test_caches_within_ttl(self) -> None:
        calls = 0

        @ttl_cached(seconds=60)
        async def fetch() -> int:
            nonlocal calls
            calls += 1
            return calls

        assert await fetch() == 1
        assert await fetch() == 1
        assert await fetch() == 1
        assert calls == 1

    async def test_expires_after_ttl(self) -> None:
        """After the TTL, the next call recomputes."""
        calls = 0

        @ttl_cached(seconds=0.05)  # 50 ms
        async def fetch() -> int:
            nonlocal calls
            calls += 1
            return calls

        assert await fetch() == 1
        await asyncio.sleep(0.1)
        assert await fetch() == 2
        assert calls == 2

    async def test_different_positional_args_cache_separately(self) -> None:
        @ttl_cached(seconds=60)
        async def fetch(x: int) -> int:
            return x * 2

        assert await fetch(3) == 6
        assert await fetch(4) == 8
        # hits for both keys
        assert await fetch(3) == 6
        assert await fetch(4) == 8

    async def test_different_kwargs_cache_separately(self) -> None:
        calls: list[tuple[str, str]] = []

        @ttl_cached(seconds=60)
        async def fetch(*, sat: str = "primary", band: str = "long") -> str:
            calls.append((sat, band))
            return f"{sat}:{band}"

        await fetch(sat="primary")
        await fetch(sat="secondary")
        await fetch(sat="primary")  # hit
        assert calls == [("primary", "long"), ("secondary", "long")]

    async def test_rejects_non_positive_ttl(self) -> None:
        with pytest.raises(ValueError, match="seconds"):
            ttl_cached(seconds=0)
        with pytest.raises(ValueError, match="seconds"):
            ttl_cached(seconds=-1)

    async def test_unhashable_arg_raises_typeerror(self) -> None:
        """Mutable args have no place in a cache key — fail loudly."""

        @ttl_cached(seconds=60)
        async def fetch(x: object) -> object:
            return x

        with pytest.raises(TypeError):
            await fetch([1, 2, 3])

    async def test_clear_all_caches_resets_every_cache(self) -> None:
        calls_a = 0
        calls_b = 0

        @ttl_cached(seconds=60)
        async def fetch_a() -> int:
            nonlocal calls_a
            calls_a += 1
            return calls_a

        @ttl_cached(seconds=60)
        async def fetch_b() -> int:
            nonlocal calls_b
            calls_b += 1
            return calls_b

        await fetch_a()
        await fetch_b()
        assert calls_a == 1
        assert calls_b == 1

        clear_all_caches()

        await fetch_a()
        await fetch_b()
        assert calls_a == 2
        assert calls_b == 2

    async def test_concurrent_misses_coalesce_under_lock(self) -> None:
        """Two concurrent callers should trigger the body only once."""
        calls = 0

        @ttl_cached(seconds=60)
        async def fetch() -> int:
            nonlocal calls
            calls += 1
            # Simulate slow upstream so the second caller queues on the lock.
            await asyncio.sleep(0.02)
            return calls

        a, b = await asyncio.gather(fetch(), fetch())
        assert a == b == 1
        assert calls == 1
