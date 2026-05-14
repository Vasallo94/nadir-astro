"""Tests for nadir.profile.schemas — Pydantic invariants."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from nadir.profile.schemas import ProfileMeta


class TestProfileMeta:
    def test_defaults_are_none(self) -> None:
        meta = ProfileMeta()
        assert meta.schema_version == 1
        assert meta.default_location is None
        assert meta.default_imaging_setup is None
        assert meta.default_visual_setup is None

    def test_frozen(self) -> None:
        meta = ProfileMeta()
        with pytest.raises(ValidationError):
            setattr(meta, "default_location", "pedralba")  # noqa: B010

    def test_extra_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            ProfileMeta.model_validate({"unknown_field": "x"})
