#!/usr/bin/env python3
"""Disable unavailable ApplicationInfo back-callback APIs in decoded Launcher3 smali."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

RELATIVE_CLASS = "com/android/launcher3/compat/ApplicationInfoCompat.smali"
FRAMEWORK_REFERENCES = (
    "Landroid/content/pm/ApplicationInfo;->setEnableOnBackInvokedCallback(Z)V",
    "Landroid/content/pm/ApplicationInfo;->isOnBackInvokedCallbackEnabled()Z",
)


def replace_method(source: str, signature: str, body: str) -> str:
    pattern = re.compile(
        r"^\.method public static "
        + re.escape(signature)
        + r"\n.*?^\.end method$",
        re.MULTILINE | re.DOTALL,
    )
    replacement = f".method public static {signature}\n{body}\n.end method"
    updated, count = pattern.subn(replacement, source)
    if count != 1:
        raise RuntimeError(f"Expected exactly one smali method {signature}; found {count}")
    return updated


def patch_tree(decoded: Path) -> list[str]:
    candidates = sorted(decoded.glob(f"smali*/{RELATIVE_CLASS}"))
    if len(candidates) != 1:
        raise RuntimeError(
            f"Expected one {RELATIVE_CLASS} below decoded smali directories; found {len(candidates)}"
        )
    smali_file = candidates[0]
    source = smali_file.read_text(encoding="utf-8")
    patched = replace_method(
        source,
        "setEnableOnBackInvokedCallback(Landroid/content/pm/ApplicationInfo;Z)V",
        "    .locals 0\n\n"
        "    # AOSP/ROM compatibility: this TestApi is absent on some frameworks.\n"
        "    # Keep the legacy back handling instead of crashing QuickstepLauncher.\n"
        "    return-void",
    )
    patched = replace_method(
        patched,
        "isOnBackInvokedCallbackEnabled(Landroid/content/pm/ApplicationInfo;)Z",
        "    .locals 1\n\n"
        "    # Report the legacy back mode when the framework getter is unavailable.\n"
        "    const/4 v0, 0x0\n\n"
        "    return v0",
    )
    smali_file.write_text(patched, encoding="utf-8")

    remaining = []
    for path in decoded.glob("smali*/**/*.smali"):
        text = path.read_text(encoding="utf-8")
        for reference in FRAMEWORK_REFERENCES:
            if reference in text:
                remaining.append(f"{path.relative_to(decoded)}: {reference}")
    if remaining:
        raise RuntimeError("Unsupported framework references remain: " + "; ".join(remaining))
    return [
        "ApplicationInfoCompat.setEnableOnBackInvokedCallback: no-op",
        "ApplicationInfoCompat.isOnBackInvokedCallbackEnabled: return false",
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decoded", type=Path, help="APKTool output directory containing smali/")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    changes = patch_tree(args.decoded)
    report = {"decoded": str(args.decoded), "changes": changes, "status": "patched"}
    text = json.dumps(report, indent=2) + "\n"
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
