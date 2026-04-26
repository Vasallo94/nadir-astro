"""Schemas for Nadir's night-session planner."""

from __future__ import annotations

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from nadir.core.schemas import Equipment, Location

ObservingMode = Literal["visual", "imaging"]
SessionStyle = Literal["efficient", "relaxed", "showpiece"]
MoonTolerance = Literal["low", "medium", "high"]
TargetClass = Literal[
    "emission_nebula",
    "galaxy",
    "globular_cluster",
    "open_cluster",
    "planetary_nebula",
    "double_star",
]
NightRating = Literal["poor", "fair", "good", "excellent"]
FramingLabel = Literal[
    "excellent",
    "good",
    "tight",
    "too_wide",
    "too_tight",
    "unknown",
]


class TimeWindow(BaseModel):
    """UTC-aware observing window."""

    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def _validate_order(self) -> TimeWindow:
        if self.end <= self.start:
            raise ValueError("end must be later than start")
        return self

    model_config = ConfigDict(frozen=True)


class SessionPreferences(BaseModel):
    """User intent and practical constraints for a night session."""

    target_classes: list[TargetClass] = Field(default_factory=list)
    mode: ObservingMode = "imaging"
    session_style: SessionStyle = "efficient"
    moon_tolerance: MoonTolerance = "medium"
    min_altitude_deg: float = Field(default=30.0, ge=0, le=90)
    max_targets: int = Field(default=4, ge=1, le=10)

    model_config = ConfigDict(frozen=True)


class CatalogTarget(BaseModel):
    """Curated night-planning target with enough metadata to rank sensibly."""

    key: str
    name: str
    target_class: TargetClass
    ra_deg: float = Field(ge=0, lt=360)
    dec_deg: float = Field(ge=-90, le=90)
    magnitude: float | None = None
    angular_size_arcmin: float | None = Field(default=None, gt=0)
    best_for_modes: tuple[ObservingMode, ...] = ("visual", "imaging")
    recommended_min_aperture_mm: float = Field(default=60.0, gt=0)
    moonlight_sensitivity: float = Field(ge=0, le=1)
    notes: str = ""

    model_config = ConfigDict(frozen=True)


class WeatherSummary(BaseModel):
    """Aggregated weather conditions across an observing window."""

    forecast_available: bool
    mean_cloud_cover_pct: float | None = Field(default=None, ge=0, le=100)
    max_cloud_cover_pct: float | None = Field(default=None, ge=0, le=100)
    mean_wind_speed_kph: float | None = Field(default=None, ge=0)
    mean_relative_humidity_pct: float | None = Field(default=None, ge=0, le=100)
    min_temperature_c: float | None = None
    max_temperature_c: float | None = None
    quality: NightRating
    note: str

    model_config = ConfigDict(frozen=True)


class NightOverview(BaseModel):
    """High-level summary of an observing window at a site."""

    location: Location
    window: TimeWindow
    computed_at: AwareDatetime
    astronomical_darkness_start: AwareDatetime | None = None
    astronomical_darkness_end: AwareDatetime | None = None
    dark_minutes: int = Field(ge=0)
    moon_illumination_fraction: float = Field(ge=0, le=1)
    moon_peak_altitude_deg: float = Field(ge=-90, le=90)
    weather_summary: WeatherSummary
    overall_rating: NightRating
    highlights: list[str] = Field(default_factory=list)

    model_config = ConfigDict(frozen=True)


class TargetVisibility(BaseModel):
    """Derived observability metrics for a curated target inside one window."""

    target: CatalogTarget
    best_time: AwareDatetime
    recommended_start: AwareDatetime | None = None
    recommended_end: AwareDatetime | None = None
    max_altitude_deg: float = Field(ge=-90, le=90)
    observable_minutes: int = Field(ge=0)
    moon_separation_deg: float = Field(ge=0, le=180)
    framing_fit_score: float = Field(ge=0, le=1)
    framing_label: FramingLabel

    model_config = ConfigDict(frozen=True)


class RankedTarget(BaseModel):
    """One ranked recommendation with explanations."""

    target: CatalogTarget
    score: float = Field(ge=0, le=100)
    best_time: AwareDatetime
    recommended_start: AwareDatetime | None = None
    recommended_end: AwareDatetime | None = None
    max_altitude_deg: float = Field(ge=-90, le=90)
    observable_minutes: int = Field(ge=0)
    moon_separation_deg: float = Field(ge=0, le=180)
    framing_fit_score: float = Field(ge=0, le=1)
    framing_label: FramingLabel
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    model_config = ConfigDict(frozen=True)


class RankedTargetsResponse(BaseModel):
    """Structured response for the `rank_targets` tool."""

    location: Location
    window: TimeWindow
    overview: NightOverview
    targets: list[RankedTarget]

    model_config = ConfigDict(frozen=True)


class SessionPlanItem(BaseModel):
    """One scheduled block within a proposed night session."""

    target: CatalogTarget
    start: AwareDatetime
    end: AwareDatetime
    best_time: AwareDatetime
    score: float = Field(ge=0, le=100)
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_order(self) -> SessionPlanItem:
        if self.end <= self.start:
            raise ValueError("end must be later than start")
        return self

    model_config = ConfigDict(frozen=True)


class SessionAlternative(BaseModel):
    """Fallback plan suggestion for changed conditions or shorter sessions."""

    title: str
    note: str
    target_names: list[str] = Field(default_factory=list)

    model_config = ConfigDict(frozen=True)


class SessionPlan(BaseModel):
    """End-to-end observing plan for a place, window, and setup."""

    location: Location
    window: TimeWindow
    computed_at: AwareDatetime
    overview: NightOverview
    targets_considered: int = Field(ge=0)
    recommended_targets: list[SessionPlanItem] = Field(default_factory=list)
    alternatives: list[SessionAlternative] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    model_config = ConfigDict(frozen=True)


class SessionRequest(BaseModel):
    """Canonical structured input for the night-session planner."""

    location: Location
    window: TimeWindow
    equipment: Equipment
    preferences: SessionPreferences = Field(default_factory=SessionPreferences)

    model_config = ConfigDict(frozen=True)
