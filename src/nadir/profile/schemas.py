"""Pydantic schemas for user-profile entries.

All models are ``frozen=True, extra="forbid"``.  Schema versioning lives at
the file root (see ``nadir.profile.store``), not per entry.
"""

from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class ProfileMeta(BaseModel):
    """Contents of ``profile.toml`` — defaults and the file's schema_version."""

    schema_version: int = 1
    default_location: str | None = None
    default_imaging_setup: str | None = None
    default_visual_setup: str | None = None

    model_config = ConfigDict(frozen=True, extra="forbid")


class LocationEntry(BaseModel):
    """An observing site in ``locations.toml``."""

    slug: str
    name: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    elevation_m: float = Field(ge=0)
    bortle: int | None = Field(default=None, ge=1, le=9)
    sqm_mag_arcsec2: float | None = Field(default=None, ge=14, le=23)
    horizon_obstruction_deg: float | None = Field(default=None, ge=0, le=90)
    timezone: str | None = None
    notes: str | None = None
    created_at: AwareDatetime

    model_config = ConfigDict(frozen=True, extra="forbid")
