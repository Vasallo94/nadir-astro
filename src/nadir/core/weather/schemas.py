"""Pydantic schemas for weather forecast points used in planning."""

from __future__ import annotations

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class WeatherPoint(BaseModel):
    """One hourly forecast point for an observing location."""

    observed_at: AwareDatetime
    temperature_c: float
    relative_humidity_pct: float = Field(ge=0, le=100)
    cloud_cover_pct: float = Field(ge=0, le=100)
    wind_speed_kph: float = Field(ge=0)
    dew_point_c: float | None = Field(default=None, allow_inf_nan=False)
    wind_250hpa_kph: float | None = Field(default=None, ge=0, allow_inf_nan=False)

    @property
    def dew_spread_c(self) -> float | None:
        """Air temperature minus dew point, in degrees Celsius."""
        if self.dew_point_c is None:
            return None
        return self.temperature_c - self.dew_point_c

    @property
    def dew_risk(self) -> bool | None:
        """Planning flag for a spread at or below 2 C, including saturation."""
        spread = self.dew_spread_c
        return None if spread is None else spread <= 2.0 + 1e-9

    model_config = ConfigDict(frozen=True)


class ForecastWindow(BaseModel):
    """Hourly forecast points filtered to a requested UTC time window."""

    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    start_utc: AwareDatetime
    end_utc: AwareDatetime
    generated_at: AwareDatetime
    points: list[WeatherPoint] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_window(self) -> ForecastWindow:
        if self.end_utc <= self.start_utc:
            raise ValueError("end_utc must be later than start_utc")
        return self

    model_config = ConfigDict(frozen=True)
