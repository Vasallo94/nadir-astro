"""Offline release checks. Header samples do not execute foreign binaries."""

import hashlib
import json
from pathlib import Path

import build_native as native
import pytest


@pytest.mark.parametrize(("system", "machine", "header", "expected"), [
    ("win32", "AMD64", b"MZ" + bytes(58) + b"\x40\0\0\0PE\0\0\x64\x86", "win32-x86_64"),
    ("linux", "x86_64", b"\x7fELF\x02\x01" + bytes(12) + b"\x3e\0", "linux-x86_64"),
    ("darwin", "x86_64", b"\xcf\xfa\xed\xfe\x07\0\0\x01", "darwin-x86_64"),
    ("darwin", "arm64", b"\xcf\xfa\xed\xfe\x0c\0\0\x01", "darwin-arm64"),
])
def test_native_headers(
    tmp_path: Path, system: str, machine: str, header: bytes, expected: str,
) -> None:
    binary = tmp_path / "nadir-mcp"
    binary.write_bytes(header.ljust(64, b"\0"))
    assert native.binary_target(binary) == expected
    assert native.target_name(system, machine) == expected


def test_reject_unknown_binary(tmp_path: Path) -> None:
    binary = tmp_path / "nadir-mcp.exe"
    binary.write_bytes(b"MZ" + bytes(62))
    with pytest.raises(ValueError, match="Unsupported"):
        native.binary_target(binary)


def test_runner_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path.resolve() / "Users" / "runner"
    checkout = home / "work" / "nadir-astro" / "nadir-astro"
    monkeypatch.setattr(native, "ROOT", checkout)
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("NADIR_BUILD_ENVIRONMENT", "github-hosted")
    monkeypatch.setenv("GITHUB_WORKSPACE", str(checkout))
    assert home.as_posix().encode() not in native.private_markers()
    for encoding in ("utf-8", "utf-16-le"):
        assert checkout.as_posix().encode(encoding) in native.private_markers()
    monkeypatch.setenv("NADIR_BUILD_ENVIRONMENT", "self-hosted")
    assert home.as_posix().encode() in native.private_markers()


def test_delivery_requires_consistent_files(tmp_path: Path) -> None:
    archive = tmp_path / "example.mcpb"
    report = tmp_path / "example.json"
    checksum = tmp_path / "example.mcpb.sha256"
    archive.write_bytes(b"example")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    report.write_text(json.dumps({
        "local_paths_detected": False, "target": "linux-x86_64", "sha256": digest,
    }))
    with pytest.raises(FileNotFoundError):
        native.check_delivery(archive, report, "linux-x86_64")
    checksum.write_text(f"{digest}  example.mcpb\n")
    native.check_delivery(archive, report, "linux-x86_64")
    with pytest.raises(ValueError, match="platform"):
        native.check_delivery(archive, report, "darwin-x86_64")
    archive.write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum"):
        native.check_delivery(archive, report, "linux-x86_64")
