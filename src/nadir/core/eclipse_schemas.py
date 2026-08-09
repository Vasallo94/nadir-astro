"""Schemas for solar eclipse circumstances."""

from __future__ import annotations

import math

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from nadir.core.schemas import Location

__all__ = [
    "EclipseCircumstances",
    "EclipseContact",
    "EclipseSitesResponse",
    "RankedEclipseSite",
    "SiteRanking",
]


class EclipseContact(BaseModel):
    """One eclipse contact, with the Sun's position at that instant."""

    when: AwareDatetime
    sun_altitude_deg: float = Field(ge=-90, le=90)
    sun_azimuth_deg: float = Field(ge=0, lt=360)

    model_config = ConfigDict(frozen=True, extra="forbid")


class EclipseCircumstances(BaseModel):
    """Local circumstances of a solar eclipse at one site.

    Every contact is ``None`` when that phase does not occur here: a partial
    site has no ``second_contact`` / ``third_contact``, and a site outside the
    eclipse entirely has only ``maximum`` (closest approach) with
    ``magnitude == 0``.
    """

    location: Location

    first_contact: EclipseContact | None
    second_contact: EclipseContact | None
    maximum: EclipseContact
    third_contact: EclipseContact | None
    fourth_contact: EclipseContact | None

    magnitude: float = Field(
        ge=0, description="Fraction of the solar diameter covered at maximum."
    )
    obscuration: float = Field(
        ge=0, le=1, description="Fraction of the solar area covered at maximum."
    )
    is_visible: bool = Field(
        description="Whether the Sun is above the geometric horizon at maximum."
    )
    is_total: bool
    is_annular: bool
    central_duration_s: float | None = Field(
        default=None, ge=0, description="Seconds between C2 and C3."
    )
    moon_sun_radius_ratio: float = Field(
        gt=0, description="Apparent lunar radius / solar radius. > 1 allows totality."
    )

    model_config = ConfigDict(frozen=True, extra="forbid")

    @property
    def partial_duration_s(self) -> float | None:
        """Seconds between C1 and C4."""
        if self.first_contact is None or self.fourth_contact is None:
            return None
        return (self.fourth_contact.when - self.first_contact.when).total_seconds()

    @property
    def headline(self) -> str:
        """One-line verdict for CLI and MCP summaries."""
        if self.magnitude <= 0:
            return "no eclipse at this site (geometric)"
        if not self.is_visible:
            return "not visible — Sun below the horizon at maximum"
        if self.is_total:
            return f"TOTAL — {self.central_duration_s:.0f} s of totality"
        if self.is_annular:
            return f"ANNULAR — {self.central_duration_s:.0f} s of annularity"
        # Floor, never round: a 99.97% partial must not print as "100.0%".
        pct = math.floor(self.obscuration * 1000) / 10
        return f"partial — {pct:.1f}% of the disk covered (mag {self.magnitude:.3f})"


class RankedEclipseSite(BaseModel):
    """Serialized site entry returned by the MCP tool."""

    rank: int = Field(ge=1)
    headline: str
    circumstances: EclipseCircumstances

    model_config = ConfigDict(frozen=True, extra="forbid")


class EclipseSitesResponse(BaseModel):
    """Stable response contract for eclipse site comparison."""

    date: str
    accuracy: str
    sites: list[RankedEclipseSite]

    model_config = ConfigDict(frozen=True, extra="forbid")


class SiteRanking(BaseModel):
    """One candidate site scored for an eclipse, for side-by-side comparison."""

    circumstances: EclipseCircumstances
    rank: int = Field(ge=1)

    model_config = ConfigDict(frozen=True, extra="forbid")
