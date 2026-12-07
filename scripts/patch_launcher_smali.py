#!/usr/bin/env python3
"""Patch unavailable framework APIs in decoded Launcher3 compatibility classes."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

BACK_RELATIVE_CLASS = "com/android/launcher3/compat/ApplicationInfoCompat.smali"
WINDOW_RELATIVE_CLASS = "com/android/launcher3/compat/WindowManagerCompat.smali"
CUTOUT_RELATIVE_CLASS = "com/android/launcher3/compat/DisplayCutoutCompat.smali"
# Kept as an alias for callers/tests from the initial back-callback fix.
RELATIVE_CLASS = BACK_RELATIVE_CLASS
FRAMEWORK_REFERENCES = (
    "Landroid/content/pm/ApplicationInfo;->setEnableOnBackInvokedCallback(Z)V",
    "Landroid/content/pm/ApplicationInfo;->isOnBackInvokedCallbackEnabled()Z",
    "Landroid/view/WindowManager;->getPossibleMaximumWindowMetrics(I)Ljava/util/Set;",
    "Landroid/view/DisplayCutout;->getRotated(IIII)Landroid/view/DisplayCutout;",
    "Landroid/view/WindowManager;->registerGlobalFreeformListener(Landroid/app/GlobalFreeformChangeListener;)V",
    "Landroid/view/WindowManager;->unregisterGlobalFreeformListener(Landroid/app/GlobalFreeformChangeListener;)V",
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


def find_one(decoded: Path, relative_class: str) -> Path:
    candidates = sorted(decoded.glob(f"smali*/{relative_class}"))
    if len(candidates) != 1:
        raise RuntimeError(
            f"Expected one {relative_class} below decoded smali directories; found {len(candidates)}"
        )
    return candidates[0]


def patch_back_callbacks(decoded: Path) -> list[str]:
    smali_file = find_one(decoded, BACK_RELATIVE_CLASS)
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
    return [
        "ApplicationInfoCompat.setEnableOnBackInvokedCallback: no-op",
        "ApplicationInfoCompat.isOnBackInvokedCallbackEnabled: return false",
    ]


def patch_window_manager(decoded: Path) -> list[str]:
    smali_file = find_one(decoded, WINDOW_RELATIVE_CLASS)
    source = smali_file.read_text(encoding="utf-8")
    patched = replace_method(
        source,
        "getPossibleMaximumWindowMetrics(Landroid/view/WindowManager;I)Ljava/util/Set;",
        "    .locals 1\n\n"
        "    # Fall back to the API-30 maximum metrics on frameworks without the newer API.\n"
        "    invoke-interface {p0}, Landroid/view/WindowManager;->getMaximumWindowMetrics()Landroid/view/WindowMetrics;\n\n"
        "    move-result-object v0\n\n"
        "    invoke-static {v0}, Ljava/util/Collections;->singleton(Ljava/lang/Object;)Ljava/util/Set;\n\n"
        "    move-result-object v0\n\n"
        "    return-object v0",
    )
    patched = replace_method(
        patched,
        "registerGlobalFreeformListener(Landroid/view/WindowManager;Landroid/app/GlobalFreeformChangeListener;)V",
        "    .locals 0\n\n"
        "    # Global freeform is optional on the ported launcher.\n"
        "    return-void",
    )
    patched = replace_method(
        patched,
        "unregisterGlobalFreeformListener(Landroid/view/WindowManager;Landroid/app/GlobalFreeformChangeListener;)V",
        "    .locals 0\n\n"
        "    # Matching no-op for ROMs without global-freeform framework APIs.\n"
        "    return-void",
    )
    smali_file.write_text(patched, encoding="utf-8")
    return [
        "WindowManagerCompat.getPossibleMaximumWindowMetrics: singleton(getMaximumWindowMetrics)",
        "WindowManagerCompat.registerGlobalFreeformListener: no-op",
        "WindowManagerCompat.unregisterGlobalFreeformListener: no-op",
    ]


def patch_display_cutout(decoded: Path) -> list[str]:
    smali_file = find_one(decoded, CUTOUT_RELATIVE_CLASS)
    source = smali_file.read_text(encoding="utf-8")
    patched = replace_method(
        source,
        "getRotated(Landroid/view/DisplayCutout;IIII)Landroid/view/DisplayCutout;",
        "    .locals 0\n\n"
        "    # Preserve the original cutout when the newer rotation API is unavailable.\n"
        "    return-object p0",
    )
    smali_file.write_text(patched, encoding="utf-8")

    # Some taskbar code bypasses DisplayCutoutCompat and calls the framework directly.
    direct_call = re.compile(
        r"invoke-virtual\s+(\{[^}]+\}),\s*"
        r"Landroid/view/DisplayCutout;->getRotated\(IIII\)Landroid/view/DisplayCutout;"
    )
    rerouted = 0
    for path in decoded.glob("smali*/**/*.smali"):
        text = path.read_text(encoding="utf-8")
        updated, count = direct_call.subn(
            r"invoke-static \1, Lcom/android/launcher3/compat/DisplayCutoutCompat;"
            r"->getRotated(Landroid/view/DisplayCutout;IIII)Landroid/view/DisplayCutout;",
            text,
        )
        if count:
            path.write_text(updated, encoding="utf-8")
            rerouted += count
    return [
        "DisplayCutoutCompat.getRotated: return original DisplayCutout",
        f"Rerouted {rerouted} direct DisplayCutout.getRotated call(s) through compatibility helper",
    ]


def patch_tree(decoded: Path) -> list[str]:
    changes = patch_back_callbacks(decoded) + patch_window_manager(decoded) + patch_display_cutout(decoded)
    remaining = []
    for path in decoded.glob("smali*/**/*.smali"):
        text = path.read_text(encoding="utf-8")
        for reference in FRAMEWORK_REFERENCES:
            if reference in text:
                remaining.append(f"{path.relative_to(decoded)}: {reference}")
    if remaining:
        raise RuntimeError("Unsupported framework references remain: " + "; ".join(remaining))
    return changes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decoded", type=Path, help="Directory containing baksmali's smali/ output")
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
