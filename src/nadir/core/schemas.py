"""Domain schemas for Nadir (Pydantic)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Discriminator, Field

from nadir.core.horizon import HorizonProfile

# ---------------------------------------------------------------------------
# ObservingMode — defined here so that nadir.core.scoring can use it without
# importing from nadir.planner (which would create a circular dependency).
# nadir.planner.schemas re-exports this for backwards compatibility.
# ---------------------------------------------------------------------------

ObservingMode = Literal["visual", "imaging"]

# ---------------------------------------------------------------------------
# DSOSubtype — moved here from nadir.data.opennc.loader in Sprint 3 Task 7.
# loader.py re-imports from here to avoid a cycle.
# ---------------------------------------------------------------------------

DSOSubtype = Literal[
    "galaxy",
    "open_cluster",
    "globular_cluster",
    "emission_nebula",
    "planetary_nebula",
    "reflection_nebula",
    "dark_nebula",
    "double_star",
    "asterism",
    "supernova_remnant",
    "other",
]


# ---------------------------------------------------------------------------
# Discriminated-union target types
# ---------------------------------------------------------------------------


class SolarTarget(BaseModel):
    """The Sun."""

    type: Literal["solar"] = "solar"
    name: str = "Sun"

    model_config = ConfigDict(frozen=True, extra="forbid")


class LunarTarget(BaseModel):
    """The Moon."""

    type: Literal["lunar"] = "lunar"
    name: str = "Moon"

    model_config = ConfigDict(frozen=True, extra="forbid")


class PlanetaryTarget(BaseModel):
    """A solar-system planet (not the Sun or Moon)."""

    type: Literal["planetary"] = "planetary"
    body_name: Literal[
        "mercury", "venus", "mars", "jupiter", "saturn", "uranus", "neptune"
    ]
    name: str

    model_config = ConfigDict(frozen=True, extra="forbid")


class DeepSkyTarget(BaseModel):
    """A deep-sky object from the OpenNGC catalog."""

    type: Literal["deep_sky"] = "deep_sky"
    name: str
    canonical_id: str
    subtype: DSOSubtype
    ra_deg: float
    dec_deg: float
    magnitude_v: float | None = None
    angular_size_major_arcmin: float | None = None
    angular_size_minor_arcmin: float | None = None
    position_angle_deg: float | None = None
    constellation: str | None = None

    model_config = ConfigDict(frozen=True, extra="forbid")


# The discriminated union — use Annotated + Discriminator for Pydantic v2.
Target = Annotated[
    SolarTarget | LunarTarget | PlanetaryTarget | DeepSkyTarget,
    Discriminator("type"),
]


# ---------------------------------------------------------------------------
# Other domain schemas (unchanged from Sprint 2)
# ---------------------------------------------------------------------------


class Location(BaseModel):
    """An observing location."""

    name: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    elevation_m: float = 0.0
    bortle: int | None = Field(default=None, ge=1, le=9)
    horizon_obstruction_deg: float | None = Field(default=None, ge=0, le=90)
    horizon_profile: HorizonProfile | None = None


class InlineLocation(Location):
    """Coordinates used without creating a stored site."""

    name: str = "Observing site"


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
    eyepiece_focal_mm: float | None = Field(default=None, gt=0)
    barlow: float = Field(default=1.0, gt=0, description="Barlow/reducer multiplier.")
    filters: list[str] = Field(default_factory=list)

    @property
    def effective_focal_mm(self) -> float:
        """Focal length after Barlow/reducer."""
        return self.focal_length_mm * self.barlow


class Session(BaseModel):
    """An observing session record."""

    target: Target
    location: Location
    equipment: Equipment
    start_utc: datetime
    end_utc: datetime | None = None
    notes: str = ""


# ---------------------------------------------------------------------------
# TargetGroup — folk-name multi-object groups (Leo Triplet, Markarian's Chain)
# ---------------------------------------------------------------------------


class TargetGroup(BaseModel):
    """A named group of deep-sky targets sharing a folk name.

    Requires at least two members.  Members are ordered; ``members[0]`` is
    treated as the canonical/primary object for framing.  Wrap-around at
    RA = 0h is not handled; folk groups are small (<5°) and this constraint
    is documented per derived property.
    """

    name: str
    members: tuple[DeepSkyTarget, ...] = Field(min_length=2)

    @property
    def primary(self) -> DeepSkyTarget:
        """The first (canonical) member of the group."""
        return self.members[0]

    @property
    def centroid_ra_dec(self) -> tuple[float, float]:
        """Arithmetic mean RA and Dec of all members (degrees).

        Assumes the group does NOT cross RA = 0h.
        """
        ras = [m.ra_deg for m in self.members]
        decs = [m.dec_deg for m in self.members]
        return (sum(ras) / len(ras), sum(decs) / len(decs))

    @property
    def bounding_box_deg(self) -> tuple[float, float]:
        """(width, height) of the bounding box in degrees.

        Assumes the group does NOT cross RA = 0h.
        """
        ras = [m.ra_deg for m in self.members]
        decs = [m.dec_deg for m in self.members]
        return (max(ras) - min(ras), max(decs) - min(decs))

    model_config = ConfigDict(frozen=True, extra="forbid")
