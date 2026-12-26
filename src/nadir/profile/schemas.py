"""Pydantic schemas for user-profile entries.

All models are ``frozen=True, extra="forbid"``.  Schema versioning lives at
the file root (see ``nadir.profile.store``), not per entry.
"""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from nadir.core.horizon import HorizonProfile

_BARREL_SIZES_MM: frozenset[float] = frozenset({24.5, 31.75, 50.8, 76.2})

TelescopeOpticalDesign = Literal[
    "refractor-achromat",
    "refractor-apo",
    "refractor-petzval",
    "newton",
    "sct",
    "edge-sct",
    "rasa",
    "hyperstar",
    "rc",
    "cdk",
    "mak-cass",
    "mak-newton",
    "solar-ha",
    "solar-white-light",
    "other",
]
CameraSensorType = Literal["mono", "osc", "dslr", "other"]
FilterType = Literal[
    "broadband",
    "light-pollution",
    "dual-band",
    "narrowband",
    "planetary",
    "solar",
    "other",
]
FilterBand = Literal[
    "luminance",
    "red",
    "green",
    "blue",
    "ha",
    "oiii",
    "sii",
    "hb",
    "uv",
    "ir",
]
FilterCompatibleMode = Literal["imaging", "visual", "planetary", "solar"]
FilterCompatibleSensor = Literal["mono", "osc", "dslr", "eyepiece", "other"]


def _default_filter_modes() -> list[FilterCompatibleMode]:
    return ["imaging"]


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
    horizon_profile: HorizonProfile | None = None
    timezone: str | None = None
    notes: str | None = None
    created_at: AwareDatetime

    model_config = ConfigDict(frozen=True, extra="forbid")


class TelescopeEntry(BaseModel):
    """Telescope optical tube in ``telescopes.toml``."""

    slug: str
    name: str
    optical_design: TelescopeOpticalDesign
    focal_mm: float = Field(gt=0)
    aperture_mm: float = Field(gt=0)
    notes: str | None = None
    created_at: AwareDatetime

    model_config = ConfigDict(frozen=True, extra="forbid")


class CameraEntry(BaseModel):
    """Imaging sensor in ``cameras.toml``."""

    slug: str
    name: str
    sensor_type: CameraSensorType
    pixel_um: float = Field(gt=0)
    sensor_width_mm: float = Field(gt=0)
    sensor_height_mm: float = Field(gt=0)
    resolution_x_px: int | None = Field(default=None, gt=0)
    resolution_y_px: int | None = Field(default=None, gt=0)
    cooled: bool | None = None
    read_noise_e: float | None = Field(default=None, ge=0)
    full_well_e: int | None = Field(default=None, gt=0)
    notes: str | None = None
    created_at: AwareDatetime

    model_config = ConfigDict(frozen=True, extra="forbid")


class FilterEntry(BaseModel):
    """Optical filter in ``filters.toml``."""

    slug: str
    name: str
    filter_type: FilterType
    compatible_modes: list[FilterCompatibleMode] = Field(default_factory=_default_filter_modes)
    compatible_sensors: list[FilterCompatibleSensor] = Field(default_factory=list)
    bands: list[FilterBand] = Field(default_factory=list)
    bandwidth_nm: float | None = Field(default=None, gt=0)
    notes: str | None = None
    created_at: AwareDatetime

    model_config = ConfigDict(frozen=True, extra="forbid")

    @model_validator(mode="after")
    def _validate_filter_semantics(self) -> FilterEntry:
        if self.filter_type in {"dual-band", "narrowband"} and not self.bands:
            raise ValueError(f"{self.filter_type} requires at least one band")
        if self.filter_type == "dual-band" and len(self.bands) < 2:
            raise ValueError("dual-band requires at least two bands")
        if self.filter_type == "narrowband" and len(self.bands) != 1:
            raise ValueError("narrowband requires exactly one band")
        return self


class EyepieceEntry(BaseModel):
    """Eyepiece in ``eyepieces.toml`` — for visual observation."""

    slug: str
    name: str
    focal_mm: float = Field(gt=0)
    afov_deg: float = Field(gt=0, le=120)
    focal_min_mm: float | None = Field(default=None, gt=0)
    focal_max_mm: float | None = Field(default=None, gt=0)
    afov_min_deg: float | None = Field(default=None, gt=0, le=120)
    afov_max_deg: float | None = Field(default=None, gt=0, le=120)
    barrel_mm: float | None = None
    eye_relief_mm: float | None = Field(default=None, gt=0)
    optical_design: str | None = None
    notes: str | None = None
    created_at: AwareDatetime

    model_config = ConfigDict(frozen=True, extra="forbid")

    @field_validator("barrel_mm")
    @classmethod
    def _barrel_must_be_standard(cls, v: float | None) -> float | None:
        if v is not None and v not in _BARREL_SIZES_MM:
            raise ValueError(
                f"barrel_mm must be one of {sorted(_BARREL_SIZES_MM)}, got {v}"
            )
        return v

    @model_validator(mode="after")
    def _validate_zoom_ranges(self) -> EyepieceEntry:
        focal_bounds = (self.focal_min_mm, self.focal_max_mm)
        if any(v is not None for v in focal_bounds):
            if self.focal_min_mm is None or self.focal_max_mm is None:
                raise ValueError("zoom focal range requires focal_min_mm and focal_max_mm")
            if self.focal_min_mm > self.focal_max_mm:
                raise ValueError("focal_min_mm cannot exceed focal_max_mm")
            if not self.focal_min_mm <= self.focal_mm <= self.focal_max_mm:
                raise ValueError("focal_mm must fall within the zoom focal range")

        afov_bounds = (self.afov_min_deg, self.afov_max_deg)
        if any(v is not None for v in afov_bounds):
            if self.afov_min_deg is None or self.afov_max_deg is None:
                raise ValueError("zoom AFOV range requires afov_min_deg and afov_max_deg")
            if self.afov_min_deg > self.afov_max_deg:
                raise ValueError("afov_min_deg cannot exceed afov_max_deg")
            if not self.afov_min_deg <= self.afov_deg <= self.afov_max_deg:
                raise ValueError("afov_deg must fall within the zoom AFOV range")

        return self


class SetupEntry(BaseModel):
    """A reusable gear combination in ``setups.toml``."""

    slug: str
    name: str
    mode: Literal["visual", "imaging"]
    telescope: str
    camera: str | None = None
    eyepiece: str | None = None
    barlow: float = Field(default=1.0, gt=0)
    reducer: float | None = Field(default=None, gt=0, le=1)
    filters: list[str] = Field(default_factory=list)
    mount: str | None = None
    coma_corrector: bool = False
    flattener: bool = False
    default_location: str | None = None
    notes: str | None = None
    created_at: AwareDatetime

    @model_validator(mode="after")
    def _validate_mode_requires_component(self) -> SetupEntry:
        if self.mode == "imaging" and self.camera is None:
            raise ValueError("setup in 'imaging' mode requires camera")
        if self.mode == "visual" and self.eyepiece is None:
            raise ValueError("setup in 'visual' mode requires eyepiece")
        if self.reducer is not None and self.barlow != 1.0:
            raise ValueError("barlow and reducer are mutually exclusive in a setup")
        return self

    model_config = ConfigDict(frozen=True, extra="forbid")
