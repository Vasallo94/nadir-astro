"""Build the local MCP extension and unpublished registry candidate from this checkout."""

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from fastmcp import Client
from fastmcp.client.transports.stdio import StdioTransport

from nadir import __version__
from nadir.mcp.server import mcp

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_NAME = "io.github.vasallo94/nadir-astro"
ENTRY = "src/nadir/mcp/server.py"
DATA = {
    "nadir/data/aliases.toml", "nadir/data/featured.toml", "nadir/data/LICENSE-OPENNGC.txt",
    "nadir/data/opennc/README.md", "nadir/data/opennc/opennc.csv",
    "nadir/data/opennc/supplement.csv",
}


def encoded(value: object) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode()


async def manifest(
    project: dict[str, Any], *, executable: str | None = None,
) -> dict[str, Any]:
    tools = sorted(await mcp.list_tools(), key=lambda t: t.name)
    if executable:
        requirement = "Includes its own runtime. "
        server = {
            "type": "binary", "entry_point": executable,
            "mcp_config": {"command": "${__dirname}/" + executable, "args": []},
        }
    else:
        requirement = "Requires uv on PATH and a first download of Python and locked dependencies. "
        server = {
            "type": "python",
            "entry_point": ENTRY,
            "mcp_config": {
                "command": "uv",
                "args": [
                    "run", "--no-config", "--directory", "${__dirname}", "--frozen", "--no-dev",
                    "--python", "3.12", "--", "python", "-I", "${__dirname}/" + ENTRY,
                ],
            },
        }
    return {
        "manifest_version": "0.3",
        "name": project["name"],
        "display_name": "Nadir Astronomy",
        "version": project["version"],
        "description": project["description"],
        "long_description": (
            f"Runs locally over stdio. {requirement}"
            "No Nadir account or hosted server. Ask to resolve M 31 "
            "offline. Profile tools can save or delete settings. Calibration reads selected "
            "FITS headers. Weather and geocoding can send coordinates or place names to "
            "Open-Meteo and Nominatim. Solar activity queries NOAA."
        ),
        "author": project["authors"][0],
        "license": project["license"],
        "repository": {"type": "git", "url": project["urls"]["Repository"]},
        "server": server,
        "tools": [
            {"name": t.name, "description": (t.description or t.name).splitlines()[0]}
            for t in tools
        ],
    }


def registry(project: dict[str, Any]) -> dict[str, Any]:
    """Draft only. Check namespace ownership and the live schema before submission."""
    return {
        "name": REGISTRY_NAME,
        "title": "Nadir Astronomy",
        "description": project["description"],
        "version": project["version"],
        "repository": {"url": project["urls"]["Repository"], "source": "github"},
        "packages": [{
            "registryType": "pypi", "identifier": project["name"],
            "version": project["version"], "transport": {"type": "stdio"},
        }],
    }


def bundle(wheel: Path, destination: Path, metadata: dict[str, Any]) -> None:
    files = {name: (ROOT / name).read_bytes() for name in (
        "pyproject.toml", "uv.lock", "README.md", "LICENSE", "THIRD_PARTY_LICENSES.md",
    )}
    files["manifest.json"] = encoded(metadata)
    with ZipFile(wheel) as package:
        for name in package.namelist():
            if name in DATA or (name.startswith("nadir/") and name.endswith(".py")):
                if ".." in name.split("/") or "\\" in name:
                    raise ValueError("Invalid wheel member")
                files["src/" + name] = package.read(name)
    if not {ENTRY, *("src/" + name for name in DATA)} <= files.keys():
        raise ValueError("Wheel is missing bundled resources or the entry point")
    with ZipFile(destination, "w") as archive:
        for name, content in sorted(files.items()):
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content, compress_type=ZIP_DEFLATED)


async def smoke_test(extension: Path, scratch: Path, offline: bool) -> None:
    """Test the generated archive, including paths with spaces, without a desktop app."""
    directory = scratch / "Nadir local"
    with ZipFile(extension) as archive:
        archive.extractall(directory)
    metadata = json.loads((directory / "manifest.json").read_bytes())
    config = metadata["server"]["mcp_config"]
    args = [a.replace("${__dirname}", str(directory)) for a in config["args"]]
    env = {k: os.environ[k] for k in (
        "TMPDIR", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "UV_CACHE_DIR", "UV_OFFLINE",
        "UV_PYTHON_DOWNLOADS", "PYTHONDONTWRITEBYTECODE",
    ) if k in os.environ}
    env["NADIR_PROFILE_DIR"] = str(scratch / "empty-profile")
    if offline:
        # Seed the extracted environment only with its own code and existing dependencies.
        import site

        if sys.version_info[:2] != (3, 12):
            raise ValueError("Offline extension verification requires Python 3.12.")
        environment = directory / ".venv"
        subprocess.run(
            ["uv", "venv", "--offline", "--no-python-downloads", "--python", sys.executable,
             str(environment)], check=True,
        )
        libs = Path(site.getsitepackages([str(environment)])[-1])
        libs.mkdir(parents=True, exist_ok=True)
        (libs / "smoke.pth").write_text(
            "\n".join([str(directory / "src"), *site.getsitepackages()]) + "\n",
            encoding="utf-8",
        )
        env.update(UV_NO_SYNC="1", UV_OFFLINE="1", UV_PYTHON_DOWNLOADS="never")
    transport = StdioTransport(
        command=config["command"], args=args, cwd=str(scratch), env=env, keep_alive=False,
    )
    async with Client(transport, init_timeout=180) as client:
        actual = {t.name for t in await client.list_tools()}
        if not actual or actual != {t["name"] for t in metadata["tools"]}:
            raise ValueError("Extension and running server disagree about the tool list")
        for name, expected in (("M 31", "NGC 224"), ("Rosette Cluster", "NGC 2244")):
            result = await client.call_tool("nadir_resolve_target", {"name": name})
            data = result.structured_content
            if not data or data["canonical_id"] != expected:
                raise ValueError(f"Unexpected catalog result for {name}")
    print(f"Verified {len(actual)} tools and two catalog lookups via stdio.")


async def build() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Reuse installed dependencies.")
    options = parser.parse_args()
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    if project["version"] != __version__ or project["name"] not in project["scripts"]:
        raise ValueError("Check package version and default MCP executable")
    if f"mcp-name: {REGISTRY_NAME}" not in (ROOT / "README.md").read_text(encoding="utf-8"):
        raise ValueError("Missing MCP registry ownership marker")
    scratch_root = ROOT / "data/tmp"
    scratch_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch_root) as tmp:
        scratch = Path(tmp)
        products = scratch / "products"
        flags = ["--offline", "--no-python-downloads"] if options.offline else []
        subprocess.run(["uv", "lock", "--check", *flags], check=True, cwd=ROOT)
        subprocess.run(
            ["uv", "build", "--wheel", "--no-create-gitignore", *flags,
             "--out-dir", str(products)], cwd=ROOT, check=True,
        )
        wheel, = products.glob("*.whl")
        extension = products / f"nadir-astro-{__version__}.mcpb"
        bundle(wheel, extension, await manifest(project))
        await smoke_test(extension, scratch, options.offline)
        (products / "server.json").write_bytes(encoded(registry(project)))
        sums = "".join(
            f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
            for p in sorted(products.iterdir())
        )
        (products / "SHA256SUMS").write_text(sums, encoding="utf-8", newline="\n")
        output = ROOT / "dist/local" / __version__
        output.mkdir(parents=True, exist_ok=True)
        for product in products.iterdir():
            product.replace(output / product.name)
        print(output)


if __name__ == "__main__":
    asyncio.run(build())
