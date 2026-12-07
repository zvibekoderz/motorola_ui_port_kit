#!/usr/bin/env python3
"""Build selective Motorola leap resource ports without cloning the firmware dump."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree

DUMP_ROOT = "https://dumps.tadiphone.dev/dumps/motorola/leap"
MAX_DOWNLOAD_BYTES = 256 * 1024 * 1024
MAX_TOTAL_BYTES = 1024 * 1024 * 1024
USER_AGENT = "motorola-ui-port-kit/1.0 (selective GitHub Actions build)"


def safe_rel(value: str) -> str:
    """Return a safe dump-relative POSIX path or raise ValueError."""
    if not value or "\\" in value or "\x00" in value:
        raise ValueError(f"Unsafe dump path: {value!r}")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or "." in path.parts:
        raise ValueError(f"Unsafe dump path: {value!r}")
    return path.as_posix()


def module_destination(relative_path: str) -> Path:
    """Map an extracted system-as-root dump path into a Magisk module."""
    rel = safe_rel(relative_path)
    parts = PurePosixPath(rel).parts
    if len(parts) >= 3 and parts[:2] == ("system", "system"):
        # Dump system/system/framework/x is Android /system/framework/x.
        return Path("system", *parts[2:])
    if len(parts) >= 2 and parts[0] in {"product", "system_ext"}:
        # Magisk overlays non-system partitions below module/system/.
        return Path("system", *parts)
    raise ValueError(f"Path is not supported by the module mapper: {rel}")


def raw_resource_destination(relative_path: str) -> Path:
    rel = safe_rel(relative_path)
    if rel.startswith("product/wallpaper/image/"):
        return Path("wallpapers", PurePosixPath(rel).name)
    if rel.startswith("product/media/wallpapers/"):
        return Path("wallpapers/defaults", PurePosixPath(rel).name)
    if rel.startswith("product/fonts/"):
        return Path("fonts", PurePosixPath(rel).name)
    if rel.startswith("product/media/audio/"):
        return Path("audio", *PurePosixPath(rel).parts[3:])
    if rel.startswith("product/media/") and rel.endswith("bootanimation.zip"):
        return Path("boot-animations", PurePosixPath(rel).name)
    raise ValueError(f"Path is not a supported static resource: {rel}")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _matches(rel: str, exact: list[str], prefixes: list[str]) -> bool:
    return rel in exact or any(rel.startswith(prefix) for prefix in prefixes)


def select_paths(
    index_lines: list[str],
    config: dict,
    include_live_wallpapers: bool,
    include_cover_wallpapers: bool,
    include_launcher: bool,
) -> dict[str, list[str]]:
    """Select only allowlisted paths and verify required files exist."""
    available = {safe_rel(line.strip()) for line in index_lines if line.strip()}
    resources = sorted(
        rel
        for rel in available
        if _matches(rel, config["resource_files"], config["resource_prefixes"])
    )
    for required in config["resource_files"]:
        if required not in available:
            raise RuntimeError(f"Required resource is absent from this dump: {required}")
    for prefix in config["resource_prefixes"]:
        if not any(rel.startswith(prefix) for rel in resources):
            raise RuntimeError(f"No dump files matched required resource prefix: {prefix}")

    groups = {"resources": resources, "live_wallpapers": [], "launcher": []}
    if include_live_wallpapers:
        required = list(config["live_wallpaper_common"]) + list(config["live_wallpaper_phone"])
        if include_cover_wallpapers:
            required += config["live_wallpaper_cover"]
        groups["live_wallpapers"] = sorted(required)
    if include_launcher:
        groups["launcher"] = sorted(config["launcher"])

    for group in ("live_wallpapers", "launcher"):
        missing = [rel for rel in groups[group] if rel not in available]
        if missing:
            raise RuntimeError(f"Required {group} files are absent: {', '.join(missing)}")
    return groups


class DumpClient:
    def __init__(self, branch: str, work: Path, dump_root: str = DUMP_ROOT):
        if not branch or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for char in branch):
            raise ValueError("dump_branch contains unsupported characters")
        self.branch = branch
        self.work = work
        self.dump_root = dump_root.rstrip("/")
        self.source = work / "source"
        self.source.mkdir(parents=True, exist_ok=True)
        self.total_bytes = 0

    def _url(self, relative_path: str) -> str:
        rel = safe_rel(relative_path)
        path = urllib.parse.quote(rel, safe="/")
        query = urllib.parse.urlencode({"h": self.branch})
        return f"{self.dump_root}/plain/{path}?{query}"

    def _fetch(self, relative_path: str, limit: int = MAX_DOWNLOAD_BYTES) -> bytes:
        url = self._url(relative_path)
        last_error: Exception | None = None
        for attempt in range(4):
            try:
                request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(request, timeout=120) as response:
                    data = response.read(limit + 1)
                if len(data) > limit:
                    raise RuntimeError(f"File exceeds the {limit}-byte download limit: {relative_path}")
                prefix = data.lstrip()[:100].lower()
                if prefix.startswith(b"<!doctype html") or prefix.startswith(b"<html"):
                    raise RuntimeError(f"Server returned HTML instead of a dump file: {relative_path}")
                if not data:
                    raise RuntimeError(f"Server returned an empty file: {relative_path}")
                return data
            except urllib.error.HTTPError as exc:
                last_error = exc
                if exc.code not in {429, 500, 502, 503, 504}:
                    break
            except (urllib.error.URLError, TimeoutError, ConnectionError, RuntimeError) as exc:
                last_error = exc
            if attempt < 3:
                time.sleep(2**attempt)
        raise RuntimeError(f"Unable to download {relative_path}: {last_error}")

    def download_index(self) -> list[str]:
        data = self._fetch("all_files.txt", limit=4 * 1024 * 1024)
        self.work.mkdir(parents=True, exist_ok=True)
        (self.work / "all_files.txt").write_bytes(data)
        return data.decode("utf-8").splitlines()

    def download(self, relative_path: str) -> Path:
        rel = safe_rel(relative_path)
        destination = self.source.joinpath(*PurePosixPath(rel).parts)
        if destination.is_file() and destination.stat().st_size:
            return destination
        data = self._fetch(rel)
        self.total_bytes += len(data)
        if self.total_bytes > MAX_TOTAL_BYTES:
            raise RuntimeError("Selected files exceed the 1 GiB per-run download limit")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".part")
        temporary.write_bytes(data)
        temporary.replace(destination)
        print(f"Downloaded {rel} ({len(data):,} bytes)", flush=True)
        return destination


def validate_download(relative_path: str, path: Path) -> None:
    suffix = path.suffix.lower()
    if suffix == ".apk":
        if not zipfile.is_zipfile(path):
            raise RuntimeError(f"Invalid APK/ZIP: {relative_path}")
        with zipfile.ZipFile(path) as archive:
            if "AndroidManifest.xml" not in archive.namelist():
                raise RuntimeError(f"APK has no AndroidManifest.xml: {relative_path}")
    elif suffix == ".jar":
        if not zipfile.is_zipfile(path):
            raise RuntimeError(f"Invalid framework JAR: {relative_path}")
    elif suffix == ".xml":
        ElementTree.parse(path)
    elif path.name.endswith("bootanimation.zip"):
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            standard = "desc.txt" in names
            motorola_video = (
                "videodesc.txt" in names
                and "sol.png" in names
                and any(name.endswith(".mp4") for name in names)
            )
            if not standard and not motorola_video:
                raise RuntimeError(
                    f"Boot animation has neither AOSP desc.txt nor Motorola video metadata: {relative_path}"
                )
    elif suffix == ".jpg":
        if path.read_bytes()[:2] != b"\xff\xd8":
            raise RuntimeError(f"Invalid JPEG: {relative_path}")
    elif suffix == ".ogg":
        if path.read_bytes()[:4] != b"OggS":
            raise RuntimeError(f"Invalid Ogg file: {relative_path}")
    elif suffix in {".ttf", ".otf"}:
        if path.read_bytes()[:4] not in {b"\x00\x01\x00\x00", b"OTTO", b"true", b"ttcf"}:
            raise RuntimeError(f"Invalid OpenType/TrueType font: {relative_path}")


def write_zip_from_directory(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(source).as_posix())
    if not zipfile.is_zipfile(destination):
        raise RuntimeError(f"Failed to create ZIP: {destination}")


def module_prop(module_id: str, name: str, run_number: int, description: str) -> str:
    return (
        f"id={module_id}\n"
        f"name={name}\n"
        f"version=1.0.0-ci{run_number}\n"
        f"versionCode={run_number}\n"
        "author=zvibekoderz\n"
        f"description={description}\n"
    )


def customize_script(minimum_sdk: int, arm64_only: bool) -> str:
    architecture_check = ""
    if arm64_only:
        architecture_check = (
            '\nif [ "${ARCH:-}" != "arm64" ]; then\n'
            '  abort "This port is packaged only for arm64 AOSP targets."\n'
            "fi\n"
        )
    return f"""#!/system/bin/sh
ui_print "Motorola leap selective AOSP port"
case "${{API:-0}}" in
  ''|*[!0-9]*) abort "Unable to determine the Android SDK level." ;;
esac
if [ "$API" -lt {minimum_sdk} ]; then
  abort "Android {minimum_sdk}+ is required. Android 17 is recommended."
fi
{architecture_check}
if [ "$API" -lt 37 ]; then
  ui_print "WARNING: Source apps target Android 17; runtime compatibility is not guaranteed."
fi
set_perm_recursive "$MODPATH/system" 0 0 0755 0644
ui_print "Reboot after installation. Remove the module to revert all changes."
"""


def make_aosp_bootanimation(source_zip: Path, destination_zip: Path) -> None:
    """Keep standard animations intact; convert Motorola video archives to a static AOSP one."""
    with zipfile.ZipFile(source_zip) as source_archive:
        names = set(source_archive.namelist())
        if "desc.txt" in names:
            shutil.copy2(source_zip, destination_zip)
            return
        if "videodesc.txt" not in names or "sol.png" not in names:
            raise RuntimeError(f"Unsupported Motorola video boot animation: {source_zip}")
        image = source_archive.read("sol.png")
    if image[:8] != b"\x89PNG\r\n\x1a\n" or len(image) < 24:
        raise RuntimeError("Motorola boot-animation sol.png is not a valid PNG")
    width = int.from_bytes(image[16:20], "big")
    height = int.from_bytes(image[20:24], "big")
    if not width or not height:
        raise RuntimeError("Motorola boot-animation PNG has invalid dimensions")
    destination_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination_zip, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as output:
        output.writestr("desc.txt", f"{width} {height} 1\np 0 0 part0\n")
        output.writestr("part0/sol.png", image)


def build_module(
    module_root: Path,
    files: list[str],
    source: Path,
    destination_zip: Path,
    properties: str,
    customize: str,
    readme: str,
    convert_video_bootanimation: bool = False,
) -> None:
    if module_root.exists():
        shutil.rmtree(module_root)
    module_root.mkdir(parents=True)
    for rel in files:
        target = module_root / module_destination(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        source_file = source.joinpath(*PurePosixPath(rel).parts)
        if convert_video_bootanimation and rel == "product/media/bootanimation.zip":
            make_aosp_bootanimation(source_file, target)
        else:
            shutil.copy2(source_file, target)
    (module_root / "module.prop").write_text(properties, encoding="utf-8")
    script = module_root / "customize.sh"
    script.write_text(customize, encoding="utf-8")
    script.chmod(0o755)
    (module_root / "README.txt").write_text(readme, encoding="utf-8")
    write_zip_from_directory(module_root, destination_zip)


def build_static_archive(source: Path, files: list[str], work: Path, destination: Path) -> None:
    staging = work / "static-staging"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    for rel in files:
        target = staging / raw_resource_destination(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source.joinpath(*PurePosixPath(rel).parts), target)
    (staging / "README.txt").write_text(
        "Motorola razr 60 ultra (leap) static resources\n\n"
        "wallpapers/: Set these JPG files through your ROM's wallpaper picker.\n"
        "audio/: Select sounds manually or place them in the corresponding user media directory.\n"
        "fonts/: Font files only; system-wide font registration depends on the target ROM.\n"
        "boot-animations/: Original Motorola video animations. The separate media module\n"
        "converts bootanimation.zip to a static AOSP desc.txt animation using sol.png.\n"
        "Cover-screen and Ready For variants are not installed by the media module.\n",
        encoding="utf-8",
    )
    write_zip_from_directory(staging, destination)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--run-number", type=int, default=1)
    parser.add_argument("--live-wallpapers", action="store_true")
    parser.add_argument("--cover-wallpapers", action="store_true")
    parser.add_argument("--launcher-source", action="store_true")
    args = parser.parse_args()
    if args.run_number < 1:
        parser.error("--run-number must be positive")
    if args.cover_wallpapers and not args.live_wallpapers:
        parser.error("--cover-wallpapers requires --live-wallpapers")

    config = json.loads(args.config.read_text(encoding="utf-8"))
    if config.get("schema_version") != 1:
        raise RuntimeError("Unsupported leap_port.json schema")
    args.work.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    client = DumpClient(args.branch, args.work)
    groups = select_paths(
        client.download_index(),
        config,
        args.live_wallpapers,
        args.cover_wallpapers,
        args.launcher_source,
    )

    all_files = sorted({rel for group in groups.values() for rel in group})
    print(f"Selected {len(all_files)} files; no firmware Git clone is used.", flush=True)
    source_manifest: dict[str, dict[str, int | str]] = {}
    for rel in all_files:
        path = client.download(rel)
        validate_download(rel, path)
        source_manifest[rel] = {"bytes": path.stat().st_size, "sha256": sha256(path)}

    source_report = args.work / "source-hashes.json"
    source_report.write_text(json.dumps(source_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    outputs: list[Path] = []
    static_zip = args.out / "leap-static-resources.zip"
    build_static_archive(client.source, groups["resources"], args.work, static_zip)
    outputs.append(static_zip)

    media_files = sorted(
        rel
        for rel in groups["resources"]
        if _matches(rel, config["media_module_files"], config["media_module_prefixes"])
    )
    media_zip = args.out / "leap-aosp-media-magisk.zip"
    build_module(
        args.work / "media-module",
        media_files,
        client.source,
        media_zip,
        module_prop(
            "motorola_leap_aosp_media",
            "Motorola Leap AOSP Media",
            args.run_number,
            "Systemless Motorola alarms, notifications, ringtones and boot animation for AOSP ROMs. Reversible by removing the module.",
        ),
        customize_script(35, False),
        "Install in Magisk or KernelSU and reboot. Contains only alarms, notifications,\n"
        "ringtones and an AOSP-compatible boot animation. Motorola's MP4 boot animation\n"
        "is converted to a static sol.png animation because generic AOSP cannot play the\n"
        "proprietary videodesc.txt format. The original is kept in the raw resource ZIP.\n"
        "UI sounds, wallpapers and fonts are kept there too to avoid unwanted replacements.\n",
        convert_video_bootanimation=True,
    )
    outputs.append(media_zip)

    if args.live_wallpapers:
        live_zip = args.out / "leap-live-wallpapers-magisk.zip"
        build_module(
            args.work / "live-wallpaper-module",
            groups["live_wallpapers"],
            client.source,
            live_zip,
            module_prop(
                "motorola_leap_live_wallpapers",
                "Motorola Leap Live Wallpapers (AOSP)",
                args.run_number,
                "Systemless live wallpapers, framework dependencies, feature declarations and scoped permissions for arm64 AOSP ROMs. Android 17 recommended.",
            ),
            customize_script(35, True),
            "Install in Magisk or KernelSU, reboot, then open the live wallpaper picker.\n"
            "The default package contains Curious Jellyfish, Delightful Pufferfish and\n"
            "Drifting Turtle. Razr cover-screen wallpapers are included only when requested.\n"
            "Do not combine this with another Motorola framework module. Remove the module\n"
            "and reboot if the ROM becomes unstable. Runtime testing on the target is required.\n",
        )
        outputs.append(live_zip)

    report = {
        "source": f"{DUMP_ROOT}/tree/?h={args.branch}",
        "branch": args.branch,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "firmware_clone_used": False,
        "selected_file_count": len(all_files),
        "downloaded_bytes_this_run": client.total_bytes,
        "outputs": [{"name": path.name, "bytes": path.stat().st_size, "sha256": sha256(path)} for path in outputs],
        "runtime_tested": False,
        "notes": [
            "Static resources are the portable, low-risk output.",
            "The media module converts Motorola's MP4 boot animation to a static AOSP desc.txt animation.",
            "APK metadata and archive integrity are validated, not runtime compatibility.",
            "Test modules on a backed-up AOSP test device before daily use.",
        ],
    }
    (args.out / "leap-port-build-report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    shutil.copy2(source_report, args.out / "leap-source-hashes.json")
    print(json.dumps(report["outputs"], indent=2), flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError, KeyError, ElementTree.ParseError, zipfile.BadZipFile) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
