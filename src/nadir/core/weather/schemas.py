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
