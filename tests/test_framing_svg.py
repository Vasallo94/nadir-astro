"""Tests for nadir.core.framing.svg.render_svg."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from nadir.core.ephemeris.schemas import TargetPosition
from nadir.core.framing.compose import compose_frame
from nadir.core.framing.schemas import FrameDescription
from nadir.core.framing.svg import render_svg
from nadir.core.schemas import Equipment, Location, Target

_FIXTURE_DIR = Path(__file__).parent / "fixtures" / "svg"


def _location() -> Location:
    return Location(name="Mahón", latitude=39.8896, longitude=4.2658, elevation_m=16.0)


def _heliostar(barlow: float) -> Equipment:
    return Equipment(
        telescope="HelioStar 100Ha",
        focal_length_mm=800.0,
        aperture_mm=100.0,
        camera="ASI432MM",
        pixel_um=9.0,
        sensor_width_mm=14.47,
        sensor_height_mm=9.94,
        barlow=barlow,
    )


def _sun_position(altitude_deg: float = 35.4) -> TargetPosition:
    return TargetPosition(
        target=Target(name="Sun", type="solar"),
        location=_location(),
        observed_at=datetime(2026, 8, 12, 17, 0, tzinfo=UTC),
        computed_at=datetime(2026, 4, 26, 12, 0, tzinfo=UTC),
        altitude_deg=altitude_deg,
        azimuth_deg=178.2,
        airmass=1.74 if altitude_deg > 0 else None,
        angular_diameter_arcmin=31.6,
        distance_au=1.012,
    )


def _frame_native() -> FrameDescription:
    return compose_frame(_sun_position(), _heliostar(barlow=1.0))


def _frame_5x() -> FrameDescription:
    return compose_frame(_sun_position(), _heliostar(barlow=5.0))


def _frame_below_horizon() -> FrameDescription:
    return compose_frame(_sun_position(altitude_deg=-12.3), _heliostar(barlow=1.0))


class TestRenderSvgStructure:
    def test_starts_with_svg_open_tag(self) -> None:
        svg = render_svg(_frame_native())
        assert svg.startswith("<svg")

    def test_ends_with_svg_close_tag(self) -> None:
        svg = render_svg(_frame_native())
        assert svg.rstrip().endswith("</svg>")

    def test_contains_solar_disk_circle(self) -> None:
        svg = render_svg(_frame_native())
        assert "<circle" in svg
        assert "#ffb000" in svg

    def test_contains_fov_rectangle(self) -> None:
        svg = render_svg(_frame_native())
        assert "<rect" in svg
        assert "#ff3030" in svg

    def test_contains_cardinal_labels(self) -> None:
        svg = render_svg(_frame_native())
        for cardinal in ("N", "E", "S", "W"):
            assert f">{cardinal}<" in svg

    def test_below_horizon_includes_banner(self) -> None:
        svg = render_svg(_frame_below_horizon())
        assert "below horizon" in svg.lower()

    def test_above_horizon_omits_banner(self) -> None:
        svg = render_svg(_frame_native())
        assert "below horizon" not in svg.lower()

    def test_location_name_xml_special_chars_are_escaped(self) -> None:
        """Place names with & or < must be HTML-escaped to keep the SVG valid."""
        loc = Location(
            name="Tom & Jerry's <Cafe>",
            latitude=39.0,
            longitude=4.0,
            elevation_m=0.0,
        )
        pos = TargetPosition(
            target=Target(name="Sun", type="solar"),
            location=loc,
            observed_at=datetime(2026, 8, 12, 17, 0, tzinfo=UTC),
            computed_at=datetime(2026, 4, 26, 12, 0, tzinfo=UTC),
            altitude_deg=35.4,
            azimuth_deg=178.2,
            airmass=1.74,
            angular_diameter_arcmin=31.6,
            distance_au=1.012,
        )
        frame = compose_frame(pos, _heliostar(barlow=1.0))
        svg = render_svg(frame)
        # Escaped entities present (quote=False keeps the apostrophe literal)
        assert "Tom &amp; Jerry's &lt;Cafe&gt;" in svg
        # Raw special chars NOT present in the title text region
        assert "Tom & Jerry" not in svg


class TestRenderSvgDispatcher:
    def test_non_solar_target_raises(self) -> None:
        # Build a synthetic FrameDescription with a non-solar target_position
        pos = TargetPosition(
            target=Target(name="Moon", type="lunar"),
            location=_location(),
            observed_at=datetime(2026, 8, 12, 17, 0, tzinfo=UTC),
            computed_at=datetime(2026, 4, 26, 12, 0, tzinfo=UTC),
            altitude_deg=35.0,
            azimuth_deg=180.0,
            airmass=1.74,
            angular_diameter_arcmin=31.0,
            distance_au=0.0026,
        )
        frame = compose_frame(pos, _heliostar(barlow=1.0))
        with pytest.raises(NotImplementedError, match="Sprint"):
            render_svg(frame)


class TestRenderSvgSnapshots:
    def test_native_heliostar_matches_snapshot(self) -> None:
        actual = render_svg(_frame_native())
        expected = (_FIXTURE_DIR / "sun_native_heliostar.svg").read_text(encoding="utf-8")
        assert actual == expected

    def test_5x_barlow_matches_snapshot(self) -> None:
        actual = render_svg(_frame_5x())
        expected = (_FIXTURE_DIR / "sun_5x_barlow.svg").read_text(encoding="utf-8")
        assert actual == expected
