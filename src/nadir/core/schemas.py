"""Domain schemas for Nadir (Pydantic)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

TargetType = Literal["deep_sky", "solar", "lunar", "planetary"]


class Location(BaseModel):
    """An observing location."""

    name: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    elevation_m: float = 0.0
    bortle: int | None = Field(default=None, ge=1, le=9)


class Equipment(BaseModel):
    """A telescope + camera + Barlow configuration."""

    telescope: str
    mount: str | None = None
    focal_length_mm: float = Field(gt=0)
    aperture_mm: float = Field(gt=0)
    camera: str
    pixel_um: float = Field(gt=0)
    sensor_width_mm: float = Field(gt=0)
    sensor_height_mm: float = Field(gt=0)
    barlow: float = Field(default=1.0, gt=0, description="Barlow/reducer multiplier.")
    filters: list[str] = Field(default_factory=list)

    @property
    def effective_focal_mm(self) -> float:
        """Focal length after Barlow/reducer."""
        return self.focal_length_mm * self.barlow


class Target(BaseModel):
    """An astronomical target."""

    name: str
    type: TargetType
    ra_deg: float | None = Field(default=None, ge=0, lt=360)
    dec_deg: float | None = Field(default=None, ge=-90, le=90)


class Session(BaseModel):
    """An observing session record."""

    target: Target
    location: Location
    equipment: Equipment
    start_utc: datetime
    end_utc: datetime | None = None
    notes: str = ""
