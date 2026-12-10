#!/usr/bin/env python3
"""Store resources.arsc/classes*.dex uncompressed and align their data offsets."""

from __future__ import annotations

import argparse
import copy
import re
import struct
import zipfile
from pathlib import Path

LOCAL_HEADER = struct.Struct("<IHHHHHIIIHH")


def alignment_for(name: str, compression: int) -> int:
    if name == "resources.arsc" or re.fullmatch(r"classes[0-9]*\.dex", name):
        return 4
    if name.endswith(".so") and compression == zipfile.ZIP_STORED:
        return 4096
    return 1


def data_offset(apk: Path, info: zipfile.ZipInfo) -> int:
    with apk.open("rb") as stream:
        stream.seek(info.header_offset)
        fields = LOCAL_HEADER.unpack(stream.read(LOCAL_HEADER.size))
    signature, _, _, _, _, _, _, _, _, name_length, extra_length = fields
    if signature != 0x04034B50:
        raise RuntimeError(f"Invalid local ZIP header in {apk}")
    return info.header_offset + LOCAL_HEADER.size + name_length + extra_length


def verify_alignment(apk: Path) -> None:
    with zipfile.ZipFile(apk) as archive:
        if archive.testzip() is not None:
            raise RuntimeError(f"ZIP CRC validation failed: {apk}")
        for info in archive.infolist():
            alignment = alignment_for(info.filename, info.compress_type)
            if alignment == 1:
                continue
            if info.compress_type != zipfile.ZIP_STORED:
                raise RuntimeError(f"Entry must be uncompressed: {info.filename}")
            offset = data_offset(apk, info)
            if offset % alignment:
                raise RuntimeError(
                    f"Entry {info.filename} is not {alignment}-byte aligned (offset {offset})"
                )


def align_apk(input_apk: Path, output_apk: Path) -> None:
    output_apk.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_apk.with_name(output_apk.name + ".part")
    with zipfile.ZipFile(input_apk) as source, zipfile.ZipFile(temporary, "w", allowZip64=True) as output:
        output.comment = source.comment
        for original in source.infolist():
            info = copy.copy(original)
            alignment = alignment_for(info.filename, info.compress_type)
            if alignment > 1:
                info.compress_type = zipfile.ZIP_STORED
            start = output.fp.tell()
            padding = (-(start + LOCAL_HEADER.size + len(info.filename) + len(info.extra))) % alignment
            info.extra = info.extra + (b"\x00" * padding)
            output.writestr(info, source.read(original))
    temporary.replace(output_apk)
    verify_alignment(output_apk)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_apk", type=Path)
    parser.add_argument("output_apk", type=Path)
    args = parser.parse_args()
    align_apk(args.input_apk, args.output_apk)
    print(f"Aligned APK: {args.output_apk}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
