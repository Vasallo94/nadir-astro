"""Read primary FITS headers from explicitly selected local directories."""

from collections import Counter
from os import fstat
from pathlib import Path
from typing import Literal
from warnings import catch_warnings, simplefilter

from astropy.io.fits import Header
from pydantic import ValidationError

from nadir.planner.calibration import CalibrationPlan, FrameSetup, Inventory, plan_calibrations

type FrameKind = Literal["light", "dark", "flat", "bias"]

_REQUIRED = {
    "camera": "INSTRUME", "exposure_s": "EXPTIME", "gain": "GAIN", "offset": "OFFSET",
    "bin_x": "XBINNING", "bin_y": "YBINNING",
    "width_px": "NAXIS1", "height_px": "NAXIS2",
}


def _with_optics(setup: FrameSetup, header: Header) -> FrameSetup:
    """Keep the sensor signature usable even if optical metadata is malformed."""
    fields = setup.model_dump()
    for field, key in (("filter_name", "FILTER"), ("telescope", "TELESCOP")):
        value = header.get(key)
        if value is not None and not isinstance(value, str):
            return setup.model_copy(update={"invalid_optics": True})
        fields[field] = (value or "").strip() or None
    fields["focal_mm"] = header.get("FOCALLEN")
    fields["rotation_deg"] = header.get("ROTATANG")
    if isinstance(fields["focal_mm"], bool) or isinstance(fields["rotation_deg"], bool):
        return setup.model_copy(update={"invalid_optics": True})
    try:
        return FrameSetup.model_validate(fields)
    except ValidationError:
        return setup.model_copy(update={"invalid_optics": True})


def _read_setup(path: Path, kind: FrameKind, optics: bool) -> FrameSetup | str:
    try:
        with path.open("rb") as stream, catch_warnings():
            simplefilter("ignore")
            header = Header.fromfile(stream)
            remaining = fstat(stream.fileno()).st_size - stream.tell()
        if header.get("SIMPLE") is not True:
            return "Invalid primary FITS header"
        if str(header.get("MASTER", "")).upper() in {"TRUE", "T", "1"} or (
            float(header.get("NCOMBINE", 1)) > 1
        ):
            return "Master or stacked image"
        if header.get("NAXIS") != 2 or header.get("BITPIX") not in (8, 16, 32, 64, -32, -64):
            return "Unsupported primary FITS image"
        image_type = str(header.get("IMAGETYP", header.get("FRAME", ""))).strip().lower()
        if kind == "bias" and image_type in ("zero", "zero frame"):
            image_type = "bias"
        if image_type not in (kind, f"{kind} frame"):
            return f"Missing or non-{kind} IMAGETYP"
        missing = [key for key in _REQUIRED.values() if header.get(key) in (None, "")]
        if kind == "dark" and header.get("SET-TEMP") in (None, ""):
            missing.append("SET-TEMP")
        if missing:
            return "Missing " + ", ".join(missing)
        values = {name: header[key] for name, key in _REQUIRED.items()}
        values["set_temp_c"] = header.get("SET-TEMP")
        if any(isinstance(v, bool) for v in values.values()):
            return "Invalid FITS settings"
        values["camera"] = str(values["camera"]).strip()
        mode = header.get("READMODE")
        setup = FrameSetup.model_validate({
            **values, "origin_x": header.get("XORGSUBF"), "origin_y": header.get("YORGSUBF"),
            "read_mode": str(mode).strip() if mode is not None else None,
        })
        if setup.exposure_s == 0 and kind != "bias":
            return "Invalid FITS settings"
        pixels = setup.width_px * setup.height_px
        if remaining < pixels * (abs(header["BITPIX"]) // 8):
            return "Truncated FITS image"
        if optics:
            setup = _with_optics(setup, header)
            if kind == "flat":
                if setup.invalid_optics:
                    return "Invalid optical settings"
                if not setup.filter_name:
                    return "Missing FILTER"
        return setup
    except ValidationError:
        return "Invalid FITS settings"
    except (OSError, EOFError, ValueError, TypeError, IndexError, OverflowError):
        return "Unreadable FITS header"


def _inventory(
    directory: Path | None, kind: FrameKind, optics: bool = False,
) -> Inventory:
    counts: Counter[FrameSetup] = Counter()
    skipped: Counter[str] = Counter()
    if directory is None:
        return counts, skipped
    seen: set[tuple[int, int]] = set()

    def on_error(_: OSError) -> None:
        skipped["Unreadable directory"] += 1

    for root, folders, files in directory.walk(on_error=on_error, follow_symlinks=False):
        folders[:] = [f for f in folders if not f.startswith(".")]
        for name in files:
            path = root / name
            if name.startswith("."):
                continue
            if path.suffix.lower() in {".gz", ".fz"} and Path(path.stem).suffix.lower() in {
                ".fit", ".fits", ".fts",
            }:
                skipped["Unsupported compressed FITS"] += 1
                continue
            if path.suffix.lower() not in {".fit", ".fits", ".fts"}:
                continue
            try:
                if path.is_symlink() or not path.is_file():
                    skipped["Link or non-regular file"] += 1
                    continue
                stat = path.stat()
                identity = (stat.st_dev, stat.st_ino)
                if identity in seen:
                    skipped["Duplicate hard link"] += 1
                    continue
                seen.add(identity)
            except OSError:
                skipped["Unreadable FITS file"] += 1
                continue
            result = _read_setup(path, kind, optics)
            if isinstance(result, str):
                skipped[result] += 1
            else:
                counts[result] += 1
    return counts, skipped


def calibration_gaps(
    lights_dir: Path, darks_dir: Path | None = None, darks_per_set: int | None = None,
    flats_dir: Path | None = None, flats_per_set: int | None = None,
    bias_dir: Path | None = None, bias_per_set: int | None = None,
) -> CalibrationPlan:
    """Validate all requested trees before reading any image headers."""
    directories = [lights_dir]
    for name, directory, count in (
        ("darks", darks_dir, darks_per_set), ("flats", flats_dir, flats_per_set),
        ("bias", bias_dir, bias_per_set),
    ):
        if (directory is None) != (count is None):
            raise ValueError(f"Provide {name}_dir and {name}_per_set together.")
        if count is not None and count < 1:
            raise ValueError(f"{name}_per_set must be positive")
        if directory is not None:
            directories.append(directory)
    if len(directories) == 1:
        raise ValueError("Choose at least one of darks, flats or bias.")
    checked: list[Path] = []
    for directory in directories:
        path = directory.resolve()
        if directory.absolute() != path or not path.is_dir():
            raise ValueError("Choose existing local directories without links.")
        if any(path.is_relative_to(p) or p.is_relative_to(path) for p in checked):
            raise ValueError("Directories must be separate, without nesting.")
        checked.append(path)
    return plan_calibrations(
        _inventory(lights_dir, "light", optics=flats_dir is not None),
        _inventory(darks_dir, "dark"), _inventory(flats_dir, "flat", optics=True),
        _inventory(bias_dir, "bias"), darks_per_set, flats_per_set, bias_per_set,
    )
