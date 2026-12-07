#!/usr/bin/env python3
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from build_leap_ports import (
    build_module,
    customize_script,
    make_aosp_bootanimation,
    module_destination,
    module_prop,
    raw_resource_destination,
    safe_rel,
    select_paths,
    validate_download,
)


class LeapPortTests(unittest.TestCase):
    def test_safe_rel_rejects_unsafe_paths(self):
        for value in ("", "/product/app/a.apk", "../all_files.txt", "product/../secret", "product\\a.apk"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                safe_rel(value)
        self.assertEqual(safe_rel("product/app/A/A.apk"), "product/app/A/A.apk")

    def test_system_as_root_mapping(self):
        self.assertEqual(
            module_destination("system/system/framework/moto.jar").as_posix(),
            "system/framework/moto.jar",
        )
        self.assertEqual(
            module_destination("product/priv-app/A/A.apk").as_posix(),
            "system/product/priv-app/A/A.apk",
        )
        self.assertEqual(
            module_destination("system_ext/etc/permissions/a.xml").as_posix(),
            "system/system_ext/etc/permissions/a.xml",
        )
        with self.assertRaises(ValueError):
            module_destination("system/framework/wrong.jar")

    def test_raw_resource_mapping(self):
        self.assertEqual(
            raw_resource_destination("product/media/audio/alarms/Argon.ogg").as_posix(),
            "audio/alarms/Argon.ogg",
        )
        self.assertEqual(
            raw_resource_destination("product/wallpaper/image/default.jpg").as_posix(),
            "wallpapers/default.jpg",
        )
        self.assertEqual(
            raw_resource_destination("product/media/bootanimation.zip").as_posix(),
            "boot-animations/bootanimation.zip",
        )

    def test_selection_is_allowlisted_and_cover_is_optional(self):
        config = json.loads(Path("port_config/leap_port.json").read_text(encoding="utf-8"))
        index = set(config["resource_files"] + config["live_wallpaper_common"] + config["live_wallpaper_phone"])
        index.update(config["live_wallpaper_cover"])
        index.update(config["launcher"])
        for prefix in config["resource_prefixes"]:
            index.add(prefix + "sample.bin")
        index.add("product/priv-app/DoNotInclude/DoNotInclude.apk")
        groups = select_paths(sorted(index), config, True, False, True)
        self.assertIn("product/fonts/sample.bin", groups["resources"])
        self.assertEqual(len(groups["live_wallpapers"]), len(config["live_wallpaper_common"] + config["live_wallpaper_phone"]))
        self.assertFalse(any("_cli" in path for path in groups["live_wallpapers"]))
        self.assertNotIn("product/priv-app/DoNotInclude/DoNotInclude.apk", sum(groups.values(), []))
        self.assertEqual(len(groups["launcher"]), 2)

    def test_motorola_video_bootanimation_gets_aosp_fallback(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "bootanimation.zip"
            png = (
                b"\x89PNG\r\n\x1a\n"
                + b"\x00\x00\x00\rIHDR"
                + (1224).to_bytes(4, "big")
                + (2992).to_bytes(4, "big")
                + b"test"
            )
            with zipfile.ZipFile(source, "w") as archive:
                archive.writestr("videodesc.txt", "1 0\n0 1\n")
                archive.writestr("01_moto.mp4", b"video")
                archive.writestr("sol.png", png)
            validate_download("product/media/bootanimation.zip", source)
            output = root / "aosp.zip"
            make_aosp_bootanimation(source, output)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(
                    archive.read("desc.txt"),
                    b"1224 2992 1\np 0 0 part0\n",
                )
                self.assertEqual(archive.read("part0/sol.png"), png)
                self.assertFalse(any(name.endswith(".mp4") for name in archive.namelist()))

    def test_module_zip_has_expected_layout(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            apk = source / "product/priv-app/A/A.apk"
            apk.parent.mkdir(parents=True)
            apk.write_bytes(b"test")
            output = root / "module.zip"
            build_module(
                root / "staging",
                ["product/priv-app/A/A.apk"],
                source,
                output,
                module_prop("test_module", "Test", 7, "test"),
                customize_script(35, True),
                "test readme\n",
            )
            with zipfile.ZipFile(output) as archive:
                names = set(archive.namelist())
                self.assertIn("module.prop", names)
                self.assertIn("customize.sh", names)
                self.assertIn("system/product/priv-app/A/A.apk", names)
                self.assertIn("versionCode=7", archive.read("module.prop").decode())
                self.assertNotIn("META-INF/com/google/android/updater-script", names)


if __name__ == "__main__":
    unittest.main()
