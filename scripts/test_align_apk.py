#!/usr/bin/env python3
import tempfile
import unittest
import zipfile
from pathlib import Path

from align_apk import align_apk, data_offset, verify_alignment


class AlignApkTests(unittest.TestCase):
    def test_resources_and_dex_are_stored_and_aligned(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source.apk"
            output = root / "aligned.apk"
            with zipfile.ZipFile(source, "w") as archive:
                archive.writestr("a.txt", b"x")
                archive.writestr("resources.arsc", b"resources", compress_type=zipfile.ZIP_DEFLATED)
                archive.writestr("classes.dex", b"dex\n039\x00payload", compress_type=zipfile.ZIP_DEFLATED)
                archive.writestr("classes2.dex", b"dex\n039\x00payload2", compress_type=zipfile.ZIP_DEFLATED)
            align_apk(source, output)
            verify_alignment(output)
            with zipfile.ZipFile(output) as archive:
                for name in ("resources.arsc", "classes.dex", "classes2.dex"):
                    info = archive.getinfo(name)
                    self.assertEqual(info.compress_type, zipfile.ZIP_STORED)
                    self.assertEqual(data_offset(output, info) % 4, 0)
                self.assertEqual(archive.read("resources.arsc"), b"resources")


if __name__ == "__main__":
    unittest.main()
