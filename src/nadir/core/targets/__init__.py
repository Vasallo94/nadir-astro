"""Resolution of human-readable names to Target objects."""

from __future__ import annotations

from nadir.core.targets.catalog import TargetNotFoundError, resolve_target

__all__ = ["TargetNotFoundError", "resolve_target"]
