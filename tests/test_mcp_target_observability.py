"""Integration tests for the MCP `target_observability` tool."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.core.targets.catalog import TargetNotFoundError
from nadir.mcp.server import target_observability

# ---------------------------------------------------------------------------
# Shared constants
# ---------------------------------------------------------------------------

MAHON_DICT = {
    "name": "Mahón",
    "latitude": 39.8896,
    "longitude": 4.2658,
    "elevation_m": 16.0,
}

# Autumn night window — M 31 transits high.
M31_START = datetime(2026, 10, 15, 19, 0, tzinfo=UTC)
M31_END = datetime(2026, 10, 16, 6, 0, tzinfo=UTC)

# Daytime window for the Sun.
SUN_START = datetime(2026, 8, 12, 8, 0, tzinfo=UTC)
SUN_END = datetime(2026, 8, 12, 16, 0, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestTargetObservabilityMcp:
    """End-to-end tests calling the MCP tool directly."""

    async def test_sun_returns_valid_response(self) -> None:
        """Sun produces a structured response; derived_metrics is None for SolarTarget."""
        result = await target_observability(
            target="Sun",
            location=MAHON_DICT,
            start=SUN_START,
            end=SUN_END,
        )
        # Top-level keys
        assert "target" in result
        assert "altitude_curve" in result
        assert "culmination_time" in result
        assert "max_altitude_deg" in result
        assert "minutes_above_min_altitude" in result
        assert "rating" in result
        # Solar target has no derived metrics
        assert result["derived_metrics"] is None
        # Moon separation is None for solar targets
        assert result["moon_separation_at_culmination_deg"] is None
        # Sun is above horizon during this daytime window
        assert result["max_altitude_deg"] > 0.0
        # Target type discriminator
        assert result["target"]["type"] == "solar"

    async def test_m31_has_derived_metrics(self, mini_opennc: None) -> None:
        """M 31 (DeepSkyTarget) must include derived_metrics."""
        result = await target_observability(
            target="M 31",
            location=MAHON_DICT,
            start=M31_START,
            end=M31_END,
        )
        assert result["derived_metrics"] is not None
        assert "surface_brightness_mag_arcsec2" in result["derived_metrics"]
        assert "moonlight_sensitivity" in result["derived_metrics"]
        assert result["target"]["type"] == "deep_sky"
        assert result["target"]["name"] == "M 31"
        assert result["culmination_time"] is not None
        assert result["minutes_above_min_altitude"] > 0

    async def test_m31_compact_matches_detailed_summary(self, mini_opennc: None) -> None:
        """The altitude curve must contain at least 100 samples for an 11h window."""
        result = await target_observability(
            target="M 31",
            location=MAHON_DICT,
            start=M31_START,
            end=M31_END,
        )
        assert result["altitude_curve"] == []
        assert result["above_threshold_windows"]
        full = await target_observability(
            target="M 31", location=MAHON_DICT, start=M31_START, end=M31_END,
            include_curve=True,
        )
        curve = full.pop("altitude_curve")
        result.pop("altitude_curve")
        assert full == result
        assert len(curve) >= 100
        # Each sample has when, altitude_deg, azimuth_deg
        sample = curve[0]
        assert "when" in sample
        assert "altitude_deg" in sample
        assert "azimuth_deg" in sample

    async def test_unknown_target_raises_error(self, mini_opennc: None) -> None:
        """An unknown target name must raise TargetNotFoundError."""
        with pytest.raises(TargetNotFoundError):
            await target_observability(
                target="Zeta Reticuli B",
                location=MAHON_DICT,
                start=M31_START,
                end=M31_END,
            )
