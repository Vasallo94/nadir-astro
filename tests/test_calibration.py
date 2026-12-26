"""Exercise the CLI and MCP against synthetic FITS in isolated directories."""

import json
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits
from fastmcp import Client
from typer.testing import CliRunner

from nadir.cli.app import app
from nadir.feeds.calibration import calibration_gaps
from nadir.mcp.server import mcp


def _frame(path: Path, kind: str, exposure: float, **overrides: object) -> None:
    hdu = fits.PrimaryHDU(np.zeros((3, 5), dtype=np.uint16))
    values = {
        "IMAGETYP": kind, "INSTRUME": "TestCAM", "EXPTIME": exposure, "GAIN": 100,
        "OFFSET": 30, "SET-TEMP": -10, "XBINNING": 1, "YBINNING": 1, **overrides,
    }
    for key, value in values.items():
        if value is not None:
            hdu.header[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    hdu.writeto(path)


async def test_trip_dark_plan_cli_and_mcp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path / "profile"))
    lights, darks = tmp_path / "lights", tmp_path / "darks"
    for exposure in (3, 10, 15, 30, 120, 180, 300):
        _frame(lights / "M42" / f"{exposure}.FIT", "Light Frame", exposure)
    _frame(lights / "M31.fits", "LIGHT", 30, FILTER="L")
    for exposure in (3, 15, 180, 300):
        for i in range(2):
            _frame(darks / f"{exposure}_{i}.fts", "Dark Frame", exposure)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    result = CliRunner().invoke(app, [
        "calibration-gaps", "--lights-dir", str(lights), "--darks-dir", str(darks),
        "--darks-per-set", "2", "--json",
    ])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    text = CliRunner().invoke(app, [
        "calibration-gaps", "--lights-dir", str(lights), "--darks-dir", str(darks),
        "--darks-per-set", "2",
    ])
    assert text.exit_code == 0 and "Missing: 6 darks, 5.33 min" in text.output
    async with Client(mcp) as client:
        call = await client.call_tool("nadir_calibration_gaps", {
            "lights_dir": str(lights), "darks_dir": str(darks), "darks_per_set": 2,
        })
    assert call.structured_content == data
    assert [s["setup"]["exposure_s"] for s in data["sets"] if s["missing"]] == [10, 30, 120]
    assert data["missing_frames"] == 6 and data["capture_seconds"] == 320
    assert data["sets"][3]["light_count"] == 2 and not data["needs_review"]
    assert before == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}


def test_partial_darks_and_mismatches(tmp_path: Path) -> None:
    lights, darks = tmp_path / "lights", tmp_path / "darks"
    _frame(lights / "one.fits", "Light", 0.5)
    _frame(darks / "one.fit", "Dark", 0.5)
    for key, value in [
        ("INSTRUME", "Other"), ("GAIN", 50), ("OFFSET", 0), ("SET-TEMP", -5),
        ("XBINNING", 2), ("YBINNING", 2), ("READMODE", "High"), ("XORGSUBF", 2),
    ]:
        _frame(darks / f"{key}.fits", "Dark", 0.5, **{key: value})
    _frame(darks / "missing.fit", "Dark", 0.5, **{"SET-TEMP": None, "CCD-TEMP": -10})
    _frame(darks / "master.fit", "Master Dark", 0.5)
    (darks / "bad.fit").write_bytes(b"broken")
    (darks / "link.fit").symlink_to(darks / "one.fit")
    plan = calibration_gaps(lights, darks, 4)
    assert plan.unmatched_darks == 8
    assert plan.needs_review and sum(plan.skipped_darks.values()) == 4
    assert plan.skipped_darks["Missing SET-TEMP"] == 1
    assert plan.missing_frames == 3 and plan.capture_seconds == 1.5


def test_surplus_cannot_cover_another_setting(tmp_path: Path) -> None:
    lights, darks = tmp_path / "lights", tmp_path / "darks"
    _frame(lights / "one.fit", "Light", 30)
    _frame(lights / "two.fit", "Light", 30, GAIN=50)
    for i in range(3):
        _frame(darks / f"{i}.fit", "Dark", 30)
    plan = calibration_gaps(lights, darks, 2)
    assert [(s.setup.gain, s.missing) for s in plan.sets] == [(50, 2), (100, 0)]
    assert plan.capture_seconds == 60


def test_empty_or_overlapping_inputs(tmp_path: Path) -> None:
    lights, darks = tmp_path / "lights", tmp_path / "darks"
    lights.mkdir()
    darks.mkdir()
    assert calibration_gaps(lights, darks, 10).needs_review
    with pytest.raises(ValueError, match="separate"):
        calibration_gaps(tmp_path, lights, 1)
    with pytest.raises(ValueError, match="positive"):
        calibration_gaps(lights, darks, 0)


def test_stacks_truncation_and_duplicate_files_do_not_count(tmp_path: Path) -> None:
    lights, darks = tmp_path / "lights", tmp_path / "darks"
    _frame(lights / "one.fit", "Light", 30)
    _frame(darks / "one.fit", "Dark", 30)
    (darks / "duplicate.fit").hardlink_to(darks / "one.fit")
    _frame(darks / "combined.fit", "Dark Frame", 30, NCOMBINE=20)
    _frame(darks / "master.fit", "Dark Frame", 30, MASTER=True)
    short = darks / "short.fit"
    _frame(short, "Dark", 30)
    short.write_bytes(short.read_bytes()[:2880])
    (lights / "more.fits.fz").write_bytes(b"unsupported")
    plan = calibration_gaps(lights, darks, 3)
    assert plan.needs_review and plan.missing_frames == 2
    assert plan.skipped_darks == {
        "Master or stacked image": 2, "Duplicate hard link": 1, "Truncated FITS image": 1,
    }
    assert plan.skipped_lights == {"Unsupported compressed FITS": 1}
    link = tmp_path / "alias"
    link.symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match="links"):
        calibration_gaps(link / "lights", darks, 3)


async def test_mixed_calibrations_cli_mcp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NADIR_PROFILE_DIR", str(tmp_path / "profile"))
    lights, darks, flats, bias = (tmp_path / d for d in ("lights", "darks", "flats", "bias"))
    for i, (exp, band, angle) in enumerate([(30, "L", 0), (60, "L", 0), (30, "R", 0),
                                            (30, "L", 180)]):
        _frame(lights / f"{i}.fit", "Light", exp, FILTER=band, ROTATANG=angle)
    _frame(darks / "one.fit", "Dark", 30)
    for i in range(3):
        _frame(flats / f"{i}.fit", "Flat Frame", 0.1 + i, FILTER="L", ROTATANG=0)
    _frame(flats / "other.fit", "Flat", 1, FILTER="R", ROTATANG=0, TELESCOP="Other")
    _frame(bias / "one.fit", "Bias Frame", 0)
    _frame(bias / "two.fit", "Zero", 0.001, FILTER="L")
    _frame(bias / "other.fit", "Bias", 0, GAIN=20)
    options = {
        "lights_dir": str(lights), "darks_dir": str(darks), "darks_per_set": 1,
        "flats_dir": str(flats), "flats_per_set": 2, "bias_dir": str(bias), "bias_per_set": 3,
    }
    args = ["calibration-gaps"]
    for key, value in options.items():
        args.extend(["--" + key.replace("_", "-"), str(value)])
    result = CliRunner().invoke(app, [*args, "--json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    async with Client(mcp) as client:
        call = await client.call_tool("nadir_calibration_gaps", options)
    assert call.structured_content == data
    assert len(data["sets"]) == 2 and data["dark_capture_seconds"] == 60
    assert data["missing_frames"] == 6 and data["capture_seconds"] is None
    assert data["unmatched_flats"] == data["unmatched_bias"] == 1
    assert [(f["light_count"], f["flat_count"], f["missing"]) for f in data["flat_sets"]] == [
        (2, 3, 0), (1, 0, 2), (1, 0, 2),
    ]
    assert len(data["bias_sets"]) == 1 and data["bias_sets"][0]["missing"] == 1
    report = CliRunner().invoke(app, args)
    assert "filter R" in report.output and "total time unknown" in report.output
    assert "2 bias, capture 1" in report.output


def test_partial_headers_only_exclude_relevant_groups(tmp_path: Path) -> None:
    lights, flats, bias = (tmp_path / d for d in ("lights", "flats", "bias"))
    for i, band in enumerate([None, "Clear"]):
        _frame(lights / f"{i}.fit", "Light", 20, FILTER=band, **{"SET-TEMP": None})
    _frame(flats / "unknown.fit", "Flat", 1, **{"SET-TEMP": None})
    _frame(flats / "zero.fit", "Flat", 0, FILTER="Clear")
    _frame(bias / "one.fit", "Bias", 0, **{"SET-TEMP": None})
    _frame(bias / "dark.fit", "Dark Flat", 0)
    _frame(bias / "stack.fit", "Bias", 0, NCOMBINE=10)
    plan = calibration_gaps(lights, flats_dir=flats, flats_per_set=2, bias_dir=bias, bias_per_set=1)
    assert plan.needs_review and plan.lights_without_filter == 1
    assert sum(plan.skipped_flats.values()) == sum(plan.skipped_bias.values()) == 2
    assert plan.bias_sets[0].light_count == 2 and plan.bias_sets[0].missing == 0
    assert plan.flat_sets[0].missing == plan.missing_frames == 2
    assert not plan.sets


def test_independent_libraries_and_targets(tmp_path: Path) -> None:
    lights, library = tmp_path / "lights", tmp_path / "library"
    _frame(lights / "one.fit", "Light", 10, FILTER="Ha")
    library.mkdir()
    with pytest.raises(ValueError, match="at least one"):
        calibration_gaps(lights)
    with pytest.raises(ValueError, match="together"):
        calibration_gaps(lights, flats_dir=library)
    with pytest.raises(ValueError, match="separate"):
        calibration_gaps(
            lights, flats_dir=library, flats_per_set=1, bias_dir=library, bias_per_set=1,
        )
    assert calibration_gaps(lights, bias_dir=library, bias_per_set=5).missing_frames == 5
    assert calibration_gaps(lights, flats_dir=library, flats_per_set=4).missing_frames == 4


def test_invalid_optics_do_not_change_dark_or_bias_plan(tmp_path: Path) -> None:
    lights, darks, flats, bias = (tmp_path / d for d in ("lights", "darks", "flats", "bias"))
    for directory in (darks, flats, bias):
        directory.mkdir()
    _frame(lights / "one.fit", "Light", 30, FILTER="L", FOCALLEN=0)
    _frame(lights / "two.fit", "Light", 30, FILTER=123)
    plan = calibration_gaps(lights, darks, 2, flats, 3, bias, 4)
    assert plan.needs_review and plan.lights_with_invalid_optics == 2
    assert not plan.flat_sets and not plan.lights_without_filter
    assert plan.sets[0].light_count == plan.bias_sets[0].light_count == 2
    assert plan.missing_frames == 6 and plan.dark_capture_seconds == 60
