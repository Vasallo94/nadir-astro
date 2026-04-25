"""Protocol describing the shape of a feed.

Feeds are plain async functions; this protocol exists as documentation and as
a structural type for code that wants to accept "any feed returning T". There
is no inheritance requirement — concrete feeds do not register against this.
"""

from __future__ import annotations

from collections.abc import Awaitable
from typing import Protocol, TypeVar

T_co = TypeVar("T_co", covariant=True)


class Feed(Protocol[T_co]):
    """Structural type for a no-argument async callable returning ``T_co``."""

    def __call__(self) -> Awaitable[T_co]: ...
