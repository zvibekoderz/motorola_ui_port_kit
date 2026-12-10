#!/usr/bin/env python3
"""Replace one classes*.dex entry in an APK, preserving every other ZIP entry."""

from __future__ import annotations

import argparse
import hashlib
import re
import zipfile
from pathlib import Path


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_apk", type=Path)
    parser.add_argument("patched_dex", type=Path)
    parser.add_argument("output_apk", type=Path)
    parser.add_argument("--entry", default="classes.dex", help="DEX entry to replace (default: classes.dex)")
    args = parser.parse_args()
    if not re.fullmatch(r"classes[0-9]*\.dex", args.entry):
        parser.error("--entry must be classes.dex, classes2.dex, classes3.dex, etc.")

    patched = args.patched_dex.read_bytes()
    if patched[:4] != b"dex\n" or not re.fullmatch(rb"0[0-9][0-9]\x00", patched[4:8]):
        raise RuntimeError("Patched file does not have a valid DEX header")
    args.output_apk.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output_apk.with_name(args.output_apk.name + ".part")

    with zipfile.ZipFile(args.input_apk) as source:
        names = source.namelist()
        if args.entry not in names:
            raise RuntimeError(f"Input APK has no {args.entry}")
        original_other_entries = {
            info.filename: digest(source.read(info))
            for info in source.infolist()
            if info.filename != args.entry
        }
        with zipfile.ZipFile(temporary, "w", allowZip64=True) as output:
            for info in source.infolist():
                data = patched if info.filename == args.entry else source.read(info)
                output.writestr(info, data)

    temporary.replace(args.output_apk)
    with zipfile.ZipFile(args.output_apk) as rebuilt:
        if rebuilt.testzip() is not None:
            raise RuntimeError("Rebuilt APK failed its ZIP CRC check")
        if digest(rebuilt.read(args.entry)) != digest(patched):
            raise RuntimeError(f"Rebuilt APK {args.entry} hash mismatch")
        for name, expected_hash in original_other_entries.items():
            if digest(rebuilt.read(name)) != expected_hash:
                raise RuntimeError(f"Unexpected change to APK entry: {name}")
    print(f"Replaced only {args.entry}: {args.output_apk}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
