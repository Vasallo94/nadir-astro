"""Plan raw calibration captures from FITS header inventories."""

from collections import Counter
from collections.abc import Callable

from pydantic import BaseModel, ConfigDict, Field


class SensorSetup(BaseModel):
    """Camera settings shared by all calibration types."""

    camera: str = Field(min_length=1)
    gain: float
    offset: float
    set_temp_c: float | None = None
    bin_x: int = Field(gt=0)
    bin_y: int = Field(gt=0)
    width_px: int = Field(gt=0)
    height_px: int = Field(gt=0)
    origin_x: int | None = Field(default=None, ge=0)
    origin_y: int | None = Field(default=None, ge=0)
    read_mode: str | None = None

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)


class DarkSetup(SensorSetup):
    exposure_s: float = Field(gt=0)
    set_temp_c: float


class FlatSetup(SensorSetup):
    filter_name: str | None = None
    telescope: str | None = None
    focal_mm: float | None = Field(default=None, gt=0)
    rotation_deg: float | None = None


class FrameSetup(FlatSetup):
    invalid_optics: bool = False
    exposure_s: float = Field(ge=0)


class CaptureSet[T: SensorSetup](BaseModel):
    setup: T
    light_count: int
    missing: int


class DarkSet(CaptureSet[DarkSetup]):
    dark_count: int
    capture_seconds: float


class FlatSet(CaptureSet[FlatSetup]):
    flat_count: int


class BiasSet(CaptureSet[SensorSetup]):
    bias_count: int


class CalibrationPlan(BaseModel):
    """The original sets field contains darks. All totals cover requested types only."""

    darks_per_set: int | None
    flats_per_set: int | None
    bias_per_set: int | None
    sets: list[DarkSet]
    flat_sets: list[FlatSet]
    bias_sets: list[BiasSet]
    missing_frames: int
    dark_capture_seconds: float
    capture_seconds: float | None
    unmatched_darks: int
    unmatched_flats: int
    unmatched_bias: int
    skipped_lights: dict[str, int]
    skipped_darks: dict[str, int]
    skipped_flats: dict[str, int]
    skipped_bias: dict[str, int]
    lights_with_invalid_optics: int
    lights_without_filter: int
    lights_without_set_temp: int
    needs_review: bool
    note: str


def _group[T: SensorSetup](
    frames: Counter[FrameSetup], signature: type[T], include: Callable[[FrameSetup], bool],
) -> Counter[T]:
    grouped: Counter[T] = Counter()
    for frame, count in frames.items():
        if include(frame):
            key = signature.model_validate(frame.model_dump(include=set(signature.model_fields)))
            grouped[key] += count
    return grouped


def _unmatched[T: SensorSetup](lights: Counter[T], library: Counter[T]) -> int:
    return sum(count for key, count in library.items() if key not in lights)


type Inventory = tuple[Counter[FrameSetup], Counter[str]]


def plan_calibrations(
    light_inventory: Inventory, dark_inventory: Inventory, flat_inventory: Inventory,
    bias_inventory: Inventory, darks_per_set: int | None, flats_per_set: int | None,
    bias_per_set: int | None,
) -> CalibrationPlan:
    """Project the same lights independently so missing metadata affects only its own plan."""
    lights, skipped_lights = light_inventory
    darks, skipped_darks = dark_inventory
    flats, skipped_flats = flat_inventory
    bias, skipped_bias = bias_inventory
    sets: list[DarkSet] = []
    flat_sets: list[FlatSet] = []
    bias_sets: list[BiasSet] = []
    unmatched_darks = unmatched_flats = unmatched_bias = 0
    invalid_optics = no_filter = no_temp = 0
    note = "Verify camera identity and frame quality. Skipped files are excluded."
    if darks_per_set is not None:
        dark_lights = _group(lights, DarkSetup, lambda f: f.set_temp_c is not None)
        dark_library = _group(darks, DarkSetup, lambda _: True)
        no_temp = lights.total() - dark_lights.total()
        unmatched_darks = _unmatched(dark_lights, dark_library)
        for dark in sorted(dark_lights, key=lambda s: (
            s.camera, s.set_temp_c, s.gain, s.offset, s.bin_x, s.bin_y,
            s.exposure_s, s.model_dump_json(),
        )):
            missing = max(0, darks_per_set - dark_library[dark])
            sets.append(DarkSet(
                setup=dark, light_count=dark_lights[dark], dark_count=dark_library[dark],
                missing=missing, capture_seconds=missing * dark.exposure_s,
            ))
        if no_temp:
            note += " Lights without SET-TEMP excluded from dark planning."
    if flats_per_set is not None:
        flat_lights = _group(
            lights, FlatSetup, lambda f: not f.invalid_optics and f.filter_name is not None,
        )
        flat_library = _group(flats, FlatSetup, lambda _: True)
        invalid_optics = sum(n for f, n in lights.items() if f.invalid_optics)
        no_filter = lights.total() - flat_lights.total() - invalid_optics
        unmatched_flats = _unmatched(flat_lights, flat_library)
        for flat in sorted(flat_lights, key=lambda s: s.model_dump_json()):
            flat_sets.append(FlatSet(
                setup=flat, light_count=flat_lights[flat], flat_count=flat_library[flat],
                missing=max(0, flats_per_set - flat_library[flat]),
            ))
        note += " Verify optical train, rotation, focus, dust and flat illumination manually."
        if invalid_optics:
            note += " Lights with invalid optical settings excluded from flat planning."
        if no_filter:
            note += " Lights without FILTER excluded from flat planning."
    if bias_per_set is not None:
        bias_lights = _group(lights, SensorSetup, lambda _: True)
        bias_library = _group(bias, SensorSetup, lambda _: True)
        unmatched_bias = _unmatched(bias_lights, bias_library)
        for sensor in sorted(bias_lights, key=lambda s: s.model_dump_json()):
            bias_sets.append(BiasSet(
                setup=sensor, light_count=bias_lights[sensor], bias_count=bias_library[sensor],
                missing=max(0, bias_per_set - bias_library[sensor]),
            ))
        note += " Verify bias exposure and camera support. Dark flats are separate."
    dark_seconds = sum(item.capture_seconds for item in sets)
    other_missing = sum(f.missing for f in flat_sets) + sum(b.missing for b in bias_sets)
    note += " Exposure only. Unknown total for missing flats/bias or incomplete light metadata."
    incomplete = not lights or any((no_filter, invalid_optics, no_temp, skipped_lights))
    return CalibrationPlan(
        darks_per_set=darks_per_set, flats_per_set=flats_per_set, bias_per_set=bias_per_set,
        sets=sets, flat_sets=flat_sets, bias_sets=bias_sets,
        missing_frames=sum(item.missing for item in sets) + other_missing,
        dark_capture_seconds=dark_seconds,
        capture_seconds=None if other_missing or incomplete else dark_seconds,
        unmatched_darks=unmatched_darks, unmatched_flats=unmatched_flats,
        unmatched_bias=unmatched_bias, skipped_lights=skipped_lights, skipped_darks=skipped_darks,
        skipped_flats=skipped_flats, skipped_bias=skipped_bias, lights_without_filter=no_filter,
        lights_without_set_temp=no_temp, lights_with_invalid_optics=invalid_optics,
        needs_review=incomplete or any((skipped_darks, skipped_flats, skipped_bias)),
        note=note,
    )
