"""Schemas for Nadir's night-session planner."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from nadir.core.schemas import (
    DeepSkyTarget,
    DSOSubtype,
    Equipment,
    Location,
    ObservingMode,
    Target,
    TargetGroup,
)
from nadir.core.scoring.schemas import DerivedTargetMetrics

# TargetClass is kept as a backwards-compatible alias for DSOSubtype.
# External code importing ``from nadir.planner.schemas import TargetClass``
# continues to work; the set of valid values widens from 6 → 11.
TargetClass = DSOSubtype

# ObservingMode re-exported from nadir.core.schemas for backwards compatibility.
# Any code importing it from here continues to work unchanged.
__all__ = ["ObservingMode", "TargetClass"]
SessionStyle = Literal["efficient", "relaxed", "showpiece"]
MoonTolerance = Literal["low", "medium", "high"]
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
    """Derived observability metrics for a deep-sky target inside one window."""

    target: DeepSkyTarget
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

    target: DeepSkyTarget
    derived_metrics: DerivedTargetMetrics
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


class AcquisitionRecommendation(BaseModel):
    """Deterministic imaging acquisition settings for one target block."""

    exposure_seconds: int = Field(gt=0)
    frame_count: int = Field(ge=1)
    total_integration_minutes: float = Field(gt=0)
    dither_every_frames: int = Field(ge=1)
    gain: str | None = None
    offset: str | None = None
    cooling: str | None = None
    filter_recommendation: str
    autofocus: str
    notes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    model_config = ConfigDict(frozen=True, extra="forbid")


class SessionPlanItem(BaseModel):
    """One scheduled block within a proposed night session.

    ``best_time`` is the recommended observation moment **inside** the
    ``[start, end]`` slot (clamped if the astronomical optimum falls outside
    the slot due to pacing).  ``astronomical_optimum_time`` exposes the
    unconstrained optimum (target's culmination / peak observability), which
    may differ from ``best_time`` when the slot was shifted to fit the night.
    """

    target: DeepSkyTarget
    start: AwareDatetime
    end: AwareDatetime
    best_time: AwareDatetime
    astronomical_optimum_time: AwareDatetime
    score: float = Field(ge=0, le=100)
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    acquisition: AcquisitionRecommendation | None = None

    @model_validator(mode="after")
    def _validate_order(self) -> SessionPlanItem:
        if self.end <= self.start:
            raise ValueError("end must be later than start")
        if not (self.start <= self.best_time <= self.end):
            raise ValueError("best_time must lie within [start, end]")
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


class AltAzSample(BaseModel):
    """One altitude/azimuth sample in an observability curve."""

    when: AwareDatetime
    altitude_deg: float
    azimuth_deg: float

    model_config = ConfigDict(frozen=True)


class TargetObservabilityResponse(BaseModel):
    """Detailed observability report for a single target or target group."""

    target: Annotated[Target | TargetGroup, Field(discriminator=None)]
    location: Location
    window: TimeWindow
    altitude_curve: tuple[AltAzSample, ...]
    culmination_time: AwareDatetime | None
    max_altitude_deg: float
    minutes_above_min_altitude: int
    moon_separation_at_culmination_deg: float | None
    derived_metrics: DerivedTargetMetrics | None
    framing_fit_score: float | None
    framing_label: FramingLabel | None
    rating: NightRating

    model_config = ConfigDict(frozen=True)
