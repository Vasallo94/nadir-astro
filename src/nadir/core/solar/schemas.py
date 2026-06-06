"""Pydantic schemas describing a snapshot of solar activity.

These types are the contract between the ``feeds`` layer (which fetches and
parses raw NOAA SWPC payloads) and the consumers (CLI, MCP tools, agent).
No I/O here — pure types and field-level validation.

A ``SolarStatus`` is a point-in-time snapshot:

- ``active_regions`` covers the most recent observed day only (the feed
  filters the historical ``solar_regions.json`` payload).
- ``latest_xray_flux`` / ``peak_xray_flux_6h`` are derived from the GOES
  long-channel (0.1-0.8 nm) time series. The short channel is ignored in v0
  because flare classification is defined against the long channel.
- ``latest_kp`` is the most recent 1-minute estimated planetary K index.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class ActiveRegion(BaseModel):
    """An active solar region (sunspot group) as reported by NOAA SWPC.

    Mirrors the subset of fields from ``/json/solar_regions.json`` that are
    useful for observing decisions. Coordinates use NOAA's signed heliographic
    convention: positive latitude is north, positive longitude is west.
    """

    number: int = Field(
        gt=0, description="NOAA active region number (e.g. 4419)."
    )
    observed_date: date
    location: str = Field(
        description="Heliographic location string, e.g. 'N15W79'."
    )
    latitude: int = Field(ge=-90, le=90)
    longitude: int = Field(ge=-180, le=180)
    area: int = Field(
        ge=0, description="Area in millionths of the solar hemisphere."
    )
    spot_class: str = Field(description="McIntosh sunspot classification.")
    magnetic_class: str | None = Field(
        default=None, description="Mount Wilson magnetic classification."
    )
    number_spots: int = Field(ge=0)
    flare_probability_c: int = Field(
        ge=0, le=100, description="24h probability of C-class flare, percent."
    )
    flare_probability_m: int = Field(ge=0, le=100)
    flare_probability_x: int = Field(ge=0, le=100)


class XrayFlux(BaseModel):
    """A single GOES long-channel (0.1-0.8 nm) X-ray flux sample."""

    time_tag: datetime
    flux_watts_per_m2: float = Field(
        gt=0, description="Instantaneous X-ray flux in W/m^2."
    )
    class_label: str = Field(
        description="NOAA flare class derived from flux (e.g. 'B5.2', 'M1.0')."
    )


class KpIndex(BaseModel):
    """A single planetary K-index sample (1-minute estimated)."""

    time_tag: datetime
    value: float = Field(
        ge=0, le=9, description="Continuous Kp estimate (e.g. 1.33)."
    )
    value_label: str = Field(
        description="NOAA Kp label with sign suffix (e.g. '1P', '2M')."
    )
    index: int = Field(ge=0, le=9, description="Integer Kp bucket, 0-9.")


class SolarStatus(BaseModel):
    """A point-in-time snapshot of solar activity composed from NOAA SWPC feeds."""

    captured_at: datetime = Field(
        description="UTC timestamp when the feed produced this snapshot."
    )
    active_regions: list[ActiveRegion] = Field(
        description="Regions observed on the most recent reporting day."
    )
    latest_xray_flux: XrayFlux
    peak_xray_flux_6h: XrayFlux = Field(
        description="Highest flux sample in the last 6 hours (long channel)."
    )
    latest_kp: KpIndex
    warnings: list[str] = Field(
        default_factory=list,
        description="Recoverable feed parse issues; empty when all inputs were clean.",
    )
