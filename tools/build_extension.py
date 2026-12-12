"""Build the Blender extension zip: bundle etcpak wheels, patch a manifest copy, validate, build.

Usage: python tools/build_extension.py [--blender PATH] [--no-validate] [--offline]
"""

from __future__ import annotations

import argparse
import logging
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # repo root, for tools.dev_paths
from tools.dev_paths import blender_exe

log = logging.getLogger("build_extension")

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "anno117_tools"
ETCPAK_VERSION = "0.9.15"
ARCHSPEC_VERSION = "0.2.8"  # etcpak imports archspec at load time (pure-Python wheel)
PLATFORM_TAGS: tuple[str, ...] = (
    "win_amd64",
    "macosx_11_0_arm64",
    "macosx_10_9_x86_64",
    "manylinux2014_x86_64",
    "manylinux_2_17_aarch64",
)
IGNORE = ("__pycache__", "*.pyc", ".pytest_cache", ".mypy_cache", ".ruff_cache", "tests", "tools", "wheels")


def ensure_wheels(wheel_dir: Path, offline: bool) -> list[Path]:
    """Download missing etcpak wheels (one per platform tag) into wheel_dir and return all of them."""
    wheel_dir.mkdir(parents=True, exist_ok=True)
    if not offline:
        for tag in PLATFORM_TAGS:
            cmd = [
                sys.executable,
                "-m",
                "pip",
                "download",
                f"etcpak=={ETCPAK_VERSION}",
                "--only-binary=:all:",
                "--no-deps",
                "--python-version",
                "3.13",
                "--platform",
                tag,
                "-d",
                str(wheel_dir),
            ]
            log.info("pip download %s", tag)
            subprocess.run(cmd, check=True, capture_output=True)
        cmd = [sys.executable, "-m", "pip", "download", f"archspec=={ARCHSPEC_VERSION}", "--only-binary=:all:"]
        subprocess.run([*cmd, "--no-deps", "-d", str(wheel_dir)], check=True, capture_output=True)
    wheels = sorted([*wheel_dir.glob(f"etcpak-{ETCPAK_VERSION}-*.whl"), *wheel_dir.glob("archspec-*.whl")])
    if not wheels:
        raise SystemExit(f"no etcpak wheels in {wheel_dir}")
    return wheels


def patched_manifest(text: str, wheels: list[Path]) -> str:
    """Return the manifest text with a wheels = [...] list before the first table (old list replaced)."""
    lines: list[str] = []
    skipping = False
    for ln in text.splitlines():
        if ln.startswith("wheels"):
            skipping = "]" not in ln
            continue
        if skipping:
            skipping = "]" not in ln
            continue
        lines.append(ln)
    entries = ",\n".join(f'  "./wheels/{w.name}"' for w in wheels)
    head = "\n".join(lines).rstrip()
    marker = "\n[permissions]"
    block = f"\nwheels = [\n{entries},\n]\n"
    if marker in head:
        return head.replace(marker, block + marker, 1) + "\n"
    return head + "\n" + block


def stage(build_dir: Path, wheels: list[Path]) -> Path:
    """Copy the package into build_dir/anno117_tools without caches, add the wheels, patch the manifest."""
    if build_dir.exists():
        shutil.rmtree(build_dir)
    target = build_dir / "anno117_tools"
    shutil.copytree(PKG, target, ignore=shutil.ignore_patterns(*IGNORE))
    (target / "wheels").mkdir()
    for wheel in wheels:
        shutil.copy2(wheel, target / "wheels" / wheel.name)
    manifest = target / "blender_manifest.toml"
    manifest.write_text(patched_manifest(manifest.read_text(encoding="utf-8"), wheels), encoding="utf-8")
    return target


def plain_zip(source: Path, dist: Path) -> Path:
    """Zip the staged extension like `blender --command extension build` does (manifest at the zip root)."""
    meta = tomllib.loads((source / "blender_manifest.toml").read_text(encoding="utf-8"))
    out = dist / f"{meta['id']}-{meta['version']}.zip"
    out.unlink(missing_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(source.rglob("*")):
            if f.is_file():
                zf.write(f, f.relative_to(source).as_posix())
    return out


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default=blender_exe(), help="default: the configured / detected Blender")
    parser.add_argument("--no-validate", action="store_true")
    parser.add_argument("--no-blender", action="store_true", help="zip with Python instead of Blender (CI)")
    parser.add_argument("--offline", action="store_true", help="use cached wheels only")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    wheels = ensure_wheels(PKG / "wheels", args.offline)
    source = stage(ROOT / "build" / "extension", wheels)
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    if args.no_blender:
        log.info("built: %s", plain_zip(source, dist).name)
        return 0
    blender = [args.blender, "--command", "extension"]
    if not args.no_validate:
        subprocess.run([*blender, "validate", str(source)], check=True)
    subprocess.run([*blender, "build", "--source-dir", str(source), "--output-dir", str(dist)], check=True)
    log.info("built: %s", ", ".join(p.name for p in dist.glob("*.zip")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
