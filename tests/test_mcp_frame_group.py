"""MCP tests for the frame_group tool."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from nadir.mcp.server import compose_frame_group

# ---------------------------------------------------------------------------
# Shared constants
# ---------------------------------------------------------------------------

MAHON_DICT = {
    "name": "Maó",
    "latitude": 39.89,
    "longitude": 4.27,
    "elevation_m": 9.0,
}

# Newton 200/1000mm at native focal length — FOV ~0.647° x 0.647°.
# The Leo Triplet bounding box is ~0.338° RA x ~0.598° Dec, which just fits
# the bbox check (both dimensions < 0.647°).  However with a Barlow the group
# does NOT fit.
NEWTON_TELESCOPE = {"focal_mm": 1000.0, "aperture_mm": 200.0, "name": "Newton 200/1000"}
NEWTON_CAMERA = {
    "pixel_um": 3.76, "sensor_width_mm": 11.3, "sensor_height_mm": 11.3, "name": "ASI533MC",
}

# Same scope + Barlow 2x → effective focal 2000mm, FOV ~0.324°.
# Leo Triplet height 0.598° > 0.324° → group does NOT fit.
BARLOW_2X = 2.0

REFERENCE_TIME = datetime(2027, 3, 15, 1, 30, tzinfo=UTC)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestMcpFrameGroup:
    async def test_leo_triplet_long_focal_does_not_fit(
        self, mini_opennc: None
    ) -> None:
        """Leo Triplet with Barlow 2x: group does not fit in FOV."""
        response = await compose_frame_group(
            group_name="Leo Triplet",
            location=MAHON_DICT,
            telescope=NEWTON_TELESCOPE,
            camera=NEWTON_CAMERA,
            barlow=BARLOW_2X,
            when=REFERENCE_TIME,
        )
        assert response["group_position"]["group"]["name"] == "Leo Triplet"
        assert len(response["group_position"]["members"]) == 3
        assert response["group_fits_in_frame"] is False
        assert "svg" in response
        assert response["svg"].startswith("<svg")

    async def test_leo_triplet_native_focal_structure(
        self, mini_opennc: None
    ) -> None:
        """compose_frame_group returns all expected top-level keys for a valid group."""
        response = await compose_frame_group(
            group_name="Leo Triplet",
            location=MAHON_DICT,
            telescope=NEWTON_TELESCOPE,
            camera=NEWTON_CAMERA,
            when=REFERENCE_TIME,
        )
        assert response["group_position"]["group"]["name"] == "Leo Triplet"
        assert len(response["group_position"]["members"]) == 3
        assert "group_fits_in_frame" in response
        assert "fov_width_deg" in response
        assert "fov_height_deg" in response
        assert "image_scale_arcsec_per_px" in response
        assert "sampling" in response
        assert "svg" in response

    async def test_include_svg_false_omits_svg(self, mini_opennc: None) -> None:
        """When include_svg=False, the response must not contain 'svg'."""
        response = await compose_frame_group(
            group_name="Leo Triplet",
            location=MAHON_DICT,
            telescope=NEWTON_TELESCOPE,
            camera=NEWTON_CAMERA,
            when=REFERENCE_TIME,
            include_svg=False,
            seeing_arcsec=3.1,
        )
        assert "svg" not in response
        assert response["assumed_seeing_arcsec"] == 3.1

    async def test_unknown_alias_errors(self, mini_opennc: None) -> None:
        """An unknown folk name raises ValueError with the queried name."""
        with pytest.raises(ValueError, match="Klingon"):
            await compose_frame_group(
                group_name="Klingon Cluster",
                location=MAHON_DICT,
                telescope=NEWTON_TELESCOPE,
                camera=NEWTON_CAMERA,
                when=REFERENCE_TIME,
            )

    async def test_singular_alias_rejected(self, mini_opennc: None) -> None:
        """A single-member alias (e.g. 'Andromeda Galaxy') must be rejected with 'frame'."""
        with pytest.raises(ValueError, match="single"):
            await compose_frame_group(
                group_name="Andromeda Galaxy",
                location=MAHON_DICT,
                telescope=NEWTON_TELESCOPE,
                camera=NEWTON_CAMERA,
                when=REFERENCE_TIME,
            )

    async def test_singular_alias_error_mentions_frame_tool(
        self, mini_opennc: None
    ) -> None:
        """The single-target error message should mention 'frame' as the correct tool."""
        with pytest.raises(ValueError) as exc:
            await compose_frame_group(
                group_name="Andromeda Galaxy",
                location=MAHON_DICT,
                telescope=NEWTON_TELESCOPE,
                camera=NEWTON_CAMERA,
                when=REFERENCE_TIME,
            )
        assert "frame" in str(exc.value)
