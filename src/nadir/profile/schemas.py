"""Pydantic schemas for user-profile entries.

All models are ``frozen=True, extra="forbid"``.  Schema versioning lives at
the file root (see ``nadir.profile.store``), not per entry.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ProfileMeta(BaseModel):
    """Contents of ``profile.toml`` — defaults and the file's schema_version."""

    schema_version: int = 1
    default_location: str | None = None
    default_imaging_setup: str | None = None
    default_visual_setup: str | None = None

    model_config = ConfigDict(frozen=True, extra="forbid")
