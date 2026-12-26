"""Build, relocate and exercise a platform-specific binary MCPB. Never publish."""

import argparse
import asyncio
import hashlib
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
import tomllib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np
from astropy.io import fits
from build_local import ROOT, encoded, manifest
from fastmcp import Client
from fastmcp.client.transports.stdio import StdioTransport

from nadir import __version__

EXE = "nadir-mcp.exe" if os.name == "nt" else "nadir-mcp"
ENTRY = "scripts/native_entry.py"
METADATA = ("fastmcp-slim", "fastmcp", "mcp", "nadir-astro")


def target_name(system: str, machine: str) -> str:
    arch = {"amd64": "x86_64", "aarch64": "arm64"}.get(machine.lower(), machine.lower())
    return f"{system}-{arch}"


def binary_target(executable: Path) -> str:
    """Read the architecture of a PyInstaller console executable, including its OS."""
    with executable.open("rb") as stream:
        header = stream.read(64)
        if len(header) == 64:
            if header.startswith(b"MZ"):
                stream.seek(int.from_bytes(header[60:64], "little"))
                pe = stream.read(6)
                if pe == b"PE\0\0\x64\x86":
                    return "win32-x86_64"
                if pe == b"PE\0\0\x64\xaa":
                    return "win32-arm64"
            if header.startswith(b"\x7fELF\x02\x01"):
                if header[18:20] == b"\x3e\0":
                    return "linux-x86_64"
                if header[18:20] == b"\xb7\0":
                    return "linux-arm64"
            if header.startswith(b"\xcf\xfa\xed\xfe\x07\0\0\x01"):
                return "darwin-x86_64"
            if header.startswith(b"\xcf\xfa\xed\xfe\x0c\0\0\x01"):
                return "darwin-arm64"
    raise ValueError(f"Unsupported executable format or architecture: {executable.name}")


def private_markers() -> set[bytes]:
    """Scan exact checkout paths even on hosted workers with generic home names."""
    roots = {ROOT, Path.home()}
    for path in (ROOT, Path(sys.base_prefix)):
        roots.update(p for p in path.parents if p.parent.name.lower() in {"users", "home"})
    # Upstream wheels can already contain /Users/runner/work/ from their own CI.
    if (
        os.environ.get("GITHUB_ACTIONS") == "true"
        and os.environ.get("NADIR_BUILD_ENVIRONMENT") == "github-hosted"
        and Path(os.environ.get("GITHUB_WORKSPACE", "")).resolve() == ROOT
    ):
        roots = {p for p in roots if p.name.lower() not in {"runner", "runneradmin"}}
        roots.add(ROOT)
    paths = {text for p in roots if p != p.parent for text in (str(p), p.as_posix())}
    return {text.encode(enc) for text in paths for enc in ("utf-8", "utf-16-le")}


def check_delivery(archive: Path, report_path: Path, target: str) -> None:
    """Require all three files and compare the written bytes to the tested archive."""
    report = json.loads(report_path.read_bytes())
    if report["local_paths_detected"] or report["target"] != target:
        raise ValueError("Artifact did not pass platform or path validation")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum = archive.with_suffix(".mcpb.sha256").read_text(encoding="utf-8")
    if digest != report["sha256"] or checksum != f"{digest}  {archive.name}\n":
        raise ValueError("Artifact checksum mismatch")


def compiler(engine: str, scratch: Path) -> tuple[list[str], Path]:
    """Use directory builds to avoid extraction on every MCP launch."""
    if engine == "pyinstaller":
        args = [
            sys.executable, "-m", "PyInstaller", "--onedir", "--name", "nadir-mcp",
            "--distpath", str(scratch / "dist"), "--workpath", str(scratch / "work"),
            "--specpath", str(scratch), "--paths", str(ROOT / "src"), "--noupx",
            "--additional-hooks-dir", str(ROOT / "scripts/native_hooks"),
            "--collect-submodules", "fastmcp.server",
        ]
        for package in ("nadir", "astropy_iers_data", "fastmcp", "mcp", "certifi"):
            args.extend(["--collect-data", package])
        for dist in METADATA:
            args.extend(["--copy-metadata", dist])
        for package in (
            "tkinter", "pytest", "mypy", "IPython", "nuitka", "PyInstaller",
            "keyring", "matplotlib",
        ):
            args.extend(["--exclude-module", package])
        return [*args, ENTRY], scratch / "dist/nadir-mcp"
    args = [
        sys.executable, "-m", "nuitka", "--mode=standalone", f"--output-dir={scratch}",
        f"--output-filename={EXE}", "--jobs=2", "--low-memory", "--update-check=never",
        "--include-package=nadir", "--noinclude-pytest-mode=nofollow",
        "--nofollow-import-to=tkinter", "--nofollow-import-to=PyInstaller",
        "--nofollow-import-to=keyring", "--nofollow-import-to=matplotlib",
        "--nofollow-import-to=*.tests",
    ]
    if sys.platform == "darwin":
        args.append("--macos-sign-identity=-")
    for package in (
        "nadir", "astropy", "astropy_iers_data", "certifi", "fastmcp", "jsonschema_specifications",
    ):
        args.append(f"--include-package-data={package}")
    for dist in (*METADATA, "httpx2"):
        args.append(f"--include-distribution-metadata={dist}")
    # Compile Nadir, retain bytecode for large dependencies to bound compiler memory.
    for package in (
        "astropy", "numpy", "fastmcp", "mcp", "httpx", "httpx2", "pydantic", "rich",
        "cryptography", "yaml", "jsonschema", "pydantic_core", "requests", "httpcore",
        "uvicorn", "authlib", "joserfc", "pygments", "markdown_it", "anyio", "starlette",
        "click", "typer",
    ):
        args.append(f"--noinclude-custom-mode={package}:bytecode")
    return [*args, ENTRY], scratch / "native_entry.dist"


def package(runtime: Path, archive: Path, metadata: dict[str, Any]) -> bool:
    """Return whether the staged package contains local build paths."""
    if not (runtime / EXE).is_file():
        raise FileNotFoundError(runtime / EXE)
    markers = private_markers()
    private = False
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as output:
        output.writestr("manifest.json", encoded(metadata))
        for name in ("LICENSE", "THIRD_PARTY_LICENSES.md"):
            output.write(ROOT / name, name)
        for file in sorted(runtime.rglob("*")):
            if not file.resolve().is_relative_to(runtime.resolve()):
                raise ValueError(f"External link in runtime: {file.name}")
            if file.is_symlink() and file.is_dir():
                raise ValueError(f"Directory links cannot be relocated: {file.name}")
            if file.is_dir() or file.name in {"direct_url.json", ".DS_Store", "RECORD"}:
                continue
            if not file.is_file() or file.name.startswith(".env") or file.suffix == ".pth":
                raise ValueError(f"Unexpected runtime member: {file.name}")
            name = "server/" + file.relative_to(runtime).as_posix()
            info = ZipInfo(name)
            info.create_system = 3
            executable = file == runtime / EXE or bool(file.stat().st_mode & 0o111)
            info.external_attr = (0o100755 if executable else 0o100644) << 16
            content = file.read_bytes()
            private |= any(marker in content for marker in markers)
            output.writestr(info, content, compress_type=ZIP_DEFLATED)
    return private


async def check_calibration(client: Client[Any], scratch: Path) -> None:
    """Exercise the packaged FITS reader against a temporary raw light and dark."""
    for kind in ("Light", "Dark"):
        folder = scratch / kind
        folder.mkdir()
        frame = fits.PrimaryHDU(np.zeros((3, 5), dtype=np.uint16))
        frame.header.update({
            "IMAGETYP": kind, "INSTRUME": "Test", "EXPTIME": 30, "GAIN": 100,
            "OFFSET": 30, "SET-TEMP": -10, "XBINNING": 1, "YBINNING": 1,
        })
        frame.writeto(folder / "example.fits")
    response = await client.call_tool("nadir_calibration_gaps", {
        "lights_dir": str(scratch / "Light"), "darks_dir": str(scratch / "Dark"),
        "darks_per_set": 3,
    })
    data = response.structured_content
    if not data or data["missing_frames"] != 2 or data["capture_seconds"] != 60:
        raise ValueError("Synthetic FITS calibration mismatch")


async def verify(archive: Path, scratch: Path) -> dict[str, Any]:
    """Run the actual extracted manifest command with no ambient Python or uv."""
    directory = scratch / "Nadir extracted"
    with ZipFile(archive) as source:
        size = sum(info.file_size for info in source.infolist())
        for info in source.infolist():
            file = Path(source.extract(info, directory))
            if info.external_attr >> 16 & 0o111:
                file.chmod(0o755)
    metadata = json.loads((directory / "manifest.json").read_bytes())
    config = metadata["server"]["mcp_config"]
    command = str(Path(config["command"].replace("${__dirname}", str(directory))))
    actual_target = binary_target(Path(command))
    if actual_target != target_name(sys.platform, platform.machine()):
        raise ValueError(f"Unexpected executable platform: {actual_target}")
    empty = scratch / "empty"
    empty.mkdir()
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "COMSPEC") if k in os.environ}
    for key in ("HOME", "USERPROFILE", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "TMPDIR",
                "TEMP", "TMP", "APPDATA", "LOCALAPPDATA", "NADIR_PROFILE_DIR"):
        path = scratch / key
        path.mkdir()
        env[key] = str(path)
    env["PATH"] = str(empty)
    runs = []
    for _ in range(3):
        start = time.monotonic()
        result = subprocess.run(
            [command, "--check"], cwd=empty, env=env, text=True, stdout=subprocess.PIPE,
            timeout=90, check=True,
        )
        runs.append(round(time.monotonic() - start, 3))
        status = json.loads(result.stdout)
        if status["version"] != __version__ or status["tools"] != len(metadata["tools"]):
            raise ValueError("Bundle version or tool count mismatch")
    transport = StdioTransport(command, config["args"], env=env, cwd=str(empty), keep_alive=False)
    start = time.monotonic()
    async with Client(transport, init_timeout=90) as client:
        tools = {t.name for t in await client.list_tools()}
        ready = time.monotonic() - start
        if tools != {t["name"] for t in metadata["tools"]}:
            raise ValueError("MCP discovery differs from the extension manifest")
        await check_calibration(client, scratch)
        for name, expected in (("M 31", "NGC 224"), ("Rosette Cluster", "NGC 2244")):
            response = await client.call_tool("nadir_resolve_target", {"name": name})
            data = response.structured_content
            if not data or data["canonical_id"] != expected:
                raise ValueError(f"Incorrect catalog result for {name}")
        cases = json.loads((ROOT / "tests/fixtures/skyfield_de421.json").read_bytes())
        frame = await client.call_tool("nadir_compose_frame", {
            "target": "Sun", "when": cases[0]["start"], "location": cases[0]["site"],
            "telescope": {"focal_mm": 800, "aperture_mm": 100},
            "camera": {"pixel_um": 3.8, "sensor_width_mm": 20, "sensor_height_mm": 15},
        })
        if not frame.structured_content or "<svg" not in frame.structured_content["svg"]:
            raise ValueError("Solar SVG generation failed")
        for case in cases:
            instant = datetime.fromisoformat(case["start"])
            for name, when, altitude in (
                ("Sun", instant, case["sun_altaz"][0]),
                (case["target"], instant + timedelta(hours=12), case["target_altaz"][0]),
            ):
                response = await client.call_tool("nadir_target_observability", {
                    "target": name, "location": case["site"], "start": when.isoformat(),
                    "end": (when + timedelta(microseconds=1)).isoformat(),
                })
                data = response.structured_content
                if not data or not math.isclose(data["max_altitude_deg"], altitude, abs_tol=0.01):
                    raise ValueError(f"Altitude mismatch for {name}")
                if name != "Sun" and not math.isclose(
                    data["moon_separation_at_culmination_deg"], case["moon_separation"],
                    abs_tol=0.01,
                ):
                    raise ValueError(f"Moon separation mismatch for {name}")
    return {
        "target": actual_target, "version": __version__,
        "bytes": archive.stat().st_size, "unpacked_bytes": size,
        "check_seconds": runs, "median_check_seconds": statistics.median(runs),
        "discovery_seconds": round(ready, 3), "tools": len(tools), "sites": len(cases),
        "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
    }


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", choices=["pyinstaller", "nuitka"])
    parser.add_argument("--target", help="Require a native host and executable for this target.")
    parser.add_argument("--runtime", type=Path, help="Reuse a trusted build under data/tmp.")
    options = parser.parse_args()
    base = ROOT / "data/tmp"
    base.mkdir(parents=True, exist_ok=True)
    target = target_name(sys.platform, platform.machine())
    if options.target and target != options.target:
        parser.error(f"Requested {options.target}, but this host is {target}.")
    tag = f"{target}-{options.engine}"
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    if project["version"] != __version__:
        parser.error("Package and runtime versions disagree.")
    if os.environ.get("GITHUB_REF_TYPE") == "tag" and (
        os.environ.get("GITHUB_REF_NAME") != f"v{__version__}"
    ):
        parser.error(f"Expected a tag matching the package version: v{__version__}")
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        scratch = Path(tmp)
        runtime = options.runtime
        if runtime is None:
            args, runtime = compiler(options.engine, scratch)
            subprocess.run(args, cwd=ROOT, stdin=subprocess.DEVNULL, check=True)
        if not runtime.resolve().is_relative_to(base.resolve()):
            parser.error("Use a trusted build inside data/tmp.")
        archive = scratch / f"nadir-astro-{__version__}-{tag}.mcpb"
        metadata = await manifest(project, executable="server/" + EXE)
        metadata["compatibility"] = {"platforms": [sys.platform]}
        private = package(runtime, archive, metadata)
        report = await verify(archive, scratch)
        report["local_paths_detected"] = private
        destination = ROOT / "dist/native" / __version__
        destination.mkdir(parents=True, exist_ok=True)
        report_path = destination / f"{tag}.json"
        report_path.write_bytes(encoded(report))
        print(encoded(report).decode())
        if private:
            raise SystemExit("Local paths detected. Kept only the benchmark report.")
        archive.replace(destination / archive.name)
        (destination / f"{archive.name}.sha256").write_text(
            f"{report['sha256']}  {archive.name}\n", encoding="utf-8", newline="\n",
        )
        check_delivery(destination / archive.name, report_path, target)


if __name__ == "__main__":
    asyncio.run(main())
