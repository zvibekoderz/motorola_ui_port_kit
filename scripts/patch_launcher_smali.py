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
CONFIG_RELATIVE_CLASS = "com/android/launcher3/compat/ResConfigurationCompat.smali"
SYSTEM_PROXY_RELATIVE_CLASS = "com/android/quickstep/util/SystemWindowManagerProxy.smali"
POLICY_RELATIVE_CLASS = "com/android/launcher3/compat/DevicePolicyManagerCompat.smali"
ALL_APPS_RELATIVE_CLASS = "com/motorola/launcher3/allapps/overlay/AllAppsApi.smali"
# Kept as an alias for callers/tests from the initial back-callback fix.
RELATIVE_CLASS = BACK_RELATIVE_CLASS
FRAMEWORK_REFERENCES = (
    "Landroid/content/pm/ApplicationInfo;->setEnableOnBackInvokedCallback(Z)V",
    "Landroid/content/pm/ApplicationInfo;->isOnBackInvokedCallbackEnabled()Z",
    "Landroid/view/WindowManager;->getPossibleMaximumWindowMetrics(I)Ljava/util/Set;",
    "Landroid/view/DisplayCutout;->getRotated(IIII)Landroid/view/DisplayCutout;",
    "Landroid/view/WindowManager;->registerGlobalFreeformListener(Landroid/app/GlobalFreeformChangeListener;)V",
    "Landroid/view/WindowManager;->unregisterGlobalFreeformListener(Landroid/app/GlobalFreeformChangeListener;)V",
    "Landroid/content/res/Configuration;->windowConfiguration:Landroid/app/WindowConfiguration;",
    "Lcom/android/internal/policy/SystemBarUtils;->getStatusBarHeight(Landroid/content/Context;)I",
    "Landroid/app/admin/DevicePolicyManager;->isDeviceManaged()Z",
    "Landroid/app/admin/DevicePolicyManager;->isOrganizationOwnedDeviceWithManagedProfile()Z",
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


def replace_virtual_method(source: str, signature: str, body: str) -> str:
    pattern = re.compile(
        r"^\.method (public|protected) " + re.escape(signature) + r"\n.*?^\.end method$",
        re.MULTILINE | re.DOTALL,
    )
    updated, count = pattern.subn(
        lambda match: f".method {match.group(1)} {signature}\n{body}\n.end method",
        source,
    )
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


def patch_resource_configuration(decoded: Path) -> list[str]:
    proxy_file = find_one(decoded, SYSTEM_PROXY_RELATIVE_CLASS)
    proxy_source = proxy_file.read_text(encoding="utf-8")
    proxy_source = replace_virtual_method(
        proxy_source,
        "getCurrentBounds(Landroid/content/Context;)Landroid/graphics/Rect;",
        "    .locals 5\n\n"
        "    new-instance v0, Landroid/graphics/Rect;\n\n"
        "    invoke-virtual {p1}, Landroid/content/Context;->getResources()Landroid/content/res/Resources;\n\n"
        "    move-result-object v1\n\n"
        "    invoke-virtual {v1}, Landroid/content/res/Resources;->getDisplayMetrics()Landroid/util/DisplayMetrics;\n\n"
        "    move-result-object v1\n\n"
        "    iget v2, v1, Landroid/util/DisplayMetrics;->widthPixels:I\n\n"
        "    iget v3, v1, Landroid/util/DisplayMetrics;->heightPixels:I\n\n"
        "    const/4 v4, 0x0\n\n"
        "    invoke-direct {v0, v4, v4, v2, v3}, Landroid/graphics/Rect;-><init>(IIII)V\n\n"
        "    return-object v0",
    )
    proxy_source = replace_virtual_method(
        proxy_source,
        "getRotation(Landroid/content/Context;)I",
        "    .locals 1\n\n"
        "    const-class v0, Landroid/view/WindowManager;\n\n"
        "    invoke-virtual {p1, v0}, Landroid/content/Context;->getSystemService(Ljava/lang/Class;)Ljava/lang/Object;\n\n"
        "    move-result-object v0\n\n"
        "    check-cast v0, Landroid/view/WindowManager;\n\n"
        "    invoke-interface {v0}, Landroid/view/WindowManager;->getDefaultDisplay()Landroid/view/Display;\n\n"
        "    move-result-object v0\n\n"
        "    invoke-virtual {v0}, Landroid/view/Display;->getRotation()I\n\n"
        "    move-result v0\n\n"
        "    return v0",
    )
    proxy_source = replace_virtual_method(
        proxy_source,
        "getStatusBarHeight(Landroid/content/Context;ZI)I",
        "    .locals 0\n\n"
        "    invoke-static {p1}, Lcom/android/launcher3/compat/ResConfigurationCompat;->getStatusBarHeight(Landroid/content/Context;)I\n\n"
        "    move-result p0\n\n"
        "    return p0",
    )
    proxy_file.write_text(proxy_source, encoding="utf-8")

    config_file = find_one(decoded, CONFIG_RELATIVE_CLASS)
    source = config_file.read_text(encoding="utf-8")
    source = replace_method(
        source,
        "getWindowConfiguration(Landroid/content/res/Resources;)Landroid/app/WindowConfiguration;",
        "    .locals 0\n\n"
        "    invoke-static {}, Lcom/android/launcher3/compat/ResConfigurationCompat;->getDefaultWindowConfiguration()Landroid/app/WindowConfiguration;\n\n"
        "    move-result-object p0\n\n"
        "    return-object p0",
    )
    source = replace_method(
        source,
        "getWcBounds(Landroid/content/res/Configuration;)Landroid/graphics/Rect;",
        "    .locals 1\n\n"
        "    new-instance v0, Landroid/graphics/Rect;\n\n"
        "    invoke-direct {v0}, Landroid/graphics/Rect;-><init>()V\n\n"
        "    return-object v0",
    )
    source = replace_method(
        source,
        "getWcActivityType(Landroid/app/ActivityManager$RunningTaskInfo;)I",
        "    .locals 0\n\n"
        "    const/4 p0, 0x1\n\n"
        "    return p0",
    )
    source = replace_method(
        source,
        "getWcWindowingMode(Landroid/app/ActivityManager$RunningTaskInfo;)I",
        "    .locals 0\n\n"
        "    const/4 p0, 0x1\n\n"
        "    return p0",
    )
    if ".method public static getDefaultWindowConfiguration()Landroid/app/WindowConfiguration;" not in source:
        source += (
            "\n.method public static getDefaultWindowConfiguration()Landroid/app/WindowConfiguration;\n"
            "    .locals 1\n\n"
            "    new-instance v0, Landroid/app/WindowConfiguration;\n\n"
            "    invoke-direct {v0}, Landroid/app/WindowConfiguration;-><init>()V\n\n"
            "    return-object v0\n"
            ".end method\n"
        )
    if ".method public static getStatusBarHeight(Landroid/content/Context;)I" not in source:
        source += (
            "\n.method public static getStatusBarHeight(Landroid/content/Context;)I\n"
            "    .locals 4\n\n"
            "    const-string v0, \"status_bar_height\"\n\n"
            "    const-string v1, \"dimen\"\n\n"
            "    const-string v2, \"android\"\n\n"
            "    invoke-virtual {p0}, Landroid/content/Context;->getResources()Landroid/content/res/Resources;\n\n"
            "    move-result-object v3\n\n"
            "    invoke-virtual {v3, v0, v1, v2}, Landroid/content/res/Resources;->getIdentifier(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)I\n\n"
            "    move-result v0\n\n"
            "    if-lez v0, :cond_status_bar_fallback\n\n"
            "    invoke-virtual {v3, v0}, Landroid/content/res/Resources;->getDimensionPixelSize(I)I\n\n"
            "    move-result v0\n\n"
            "    return v0\n\n"
            "    :cond_status_bar_fallback\n"
            "    const/16 v0, 0x18\n\n"
            "    invoke-virtual {v3}, Landroid/content/res/Resources;->getDisplayMetrics()Landroid/util/DisplayMetrics;\n\n"
            "    move-result-object v3\n\n"
            "    iget v3, v3, Landroid/util/DisplayMetrics;->density:F\n\n"
            "    int-to-float v0, v0\n\n"
            "    mul-float v0, v0, v3\n\n"
            "    float-to-int v0, v0\n\n"
            "    return v0\n"
            ".end method\n"
        )
    config_file.write_text(source, encoding="utf-8")

    direct_field = re.compile(
        r"iget-object\s+(\w+),\s*\w+,\s*"
        r"Landroid/content/res/Configuration;->windowConfiguration:Landroid/app/WindowConfiguration;"
    )
    rerouted = 0
    for path in decoded.glob("smali*/**/*.smali"):
        text = path.read_text(encoding="utf-8")
        updated, count = direct_field.subn(
            r"invoke-static {}, Lcom/android/launcher3/compat/ResConfigurationCompat;"
            r"->getDefaultWindowConfiguration()Landroid/app/WindowConfiguration;\n\n"
            r"    move-result-object \1",
            text,
        )
        if count:
            path.write_text(updated, encoding="utf-8")
            rerouted += count

    status_bar_calls = 0
    framework_status_bar = (
        "Lcom/android/internal/policy/SystemBarUtils;->getStatusBarHeight(Landroid/content/Context;)I"
    )
    compat_status_bar = (
        "Lcom/android/launcher3/compat/ResConfigurationCompat;->getStatusBarHeight(Landroid/content/Context;)I"
    )
    for path in decoded.glob("smali*/**/*.smali"):
        text = path.read_text(encoding="utf-8")
        count = text.count(framework_status_bar)
        if count:
            path.write_text(text.replace(framework_status_bar, compat_status_bar), encoding="utf-8")
            status_bar_calls += count
    return [
        "SystemWindowManagerProxy.getCurrentBounds: DisplayMetrics fallback",
        "SystemWindowManagerProxy.getRotation: Display.getRotation fallback",
        "ResConfigurationCompat: safe standard/fullscreen/default fallbacks",
        f"Rerouted {rerouted} direct Configuration.windowConfiguration read(s)",
        f"SystemBarUtils.getStatusBarHeight: public resource fallback for {status_bar_calls} call(s)",
    ]


def patch_device_policy_overlay(decoded: Path) -> list[str]:
    policy_file = find_one(decoded, POLICY_RELATIVE_CLASS)
    source = policy_file.read_text(encoding="utf-8")
    for signature in (
        "isCope(Landroid/app/admin/DevicePolicyManager;)Z",
        "isDeviceManaged(Landroid/app/admin/DevicePolicyManager;)Z",
        "isDeviceManagedOrCope(Landroid/app/admin/DevicePolicyManager;)Z",
        "isDeviceManagedOrCope(Landroid/content/Context;)Z",
    ):
        source = replace_method(
            source,
            signature,
            "    .locals 0\n\n"
            "    # Non-root ports cannot use privileged device-management APIs.\n"
            "    const/4 p0, 0x0\n\n"
            "    return p0",
        )
    policy_file.write_text(source, encoding="utf-8")

    all_apps_file = find_one(decoded, ALL_APPS_RELATIVE_CLASS)
    source = all_apps_file.read_text(encoding="utf-8")
    source = replace_method(
        source,
        "isDeviceManagedOrCope(Landroid/content/Context;)Z",
        "    .locals 0\n\n"
        "    const/4 p0, 0x0\n\n"
        "    return p0",
    )
    source = replace_method(
        source,
        "loadAllAppsOverlayConfig(Landroid/content/Context;)V",
        "    .locals 0\n\n"
        "    # Enterprise/COPE overlay configuration is removed for the non-root port.\n"
        "    return-void",
    )
    source = replace_method(
        source,
        "getAllAppsOverlayPkg(Landroid/content/Context;)Ljava/lang/String;",
        "    .locals 0\n\n"
        "    # Empty package selects no overlay without Kotlin null failures.\n"
        "    const-string p0, \"\"\n\n"
        "    return-object p0",
    )
    all_apps_file.write_text(source, encoding="utf-8")
    return [
        "DevicePolicyManagerCompat: device-managed/COPE checks return false",
        "AllAppsApi: privileged overlay configuration disabled",
        "AllAppsApi.getAllAppsOverlayPkg: empty package (overlay removed)",
    ]


def patch_smali_tool_quirks(decoded: Path) -> list[str]:
    old_instruction = (
        "invoke-polymorphic {p0, p1}, Ljava/lang/invoke/MethodHandle;->invoke([Ljava/lang/Object;)"
        "Ljava/lang/Object;, ([Ljava/lang/Object;)Ljava/lang/Object;"
    )
    new_instruction = (
        "invoke-virtual {p0, p1}, Ljava/lang/invoke/MethodHandle;->invokeWithArguments([Ljava/lang/Object;)"
        "Ljava/lang/Object;"
    )
    replacements = 0
    for path in decoded.glob("smali*/**/*.smali"):
        text = path.read_text(encoding="utf-8")
        count = text.count(old_instruction)
        if count:
            path.write_text(text.replace(old_instruction, new_instruction), encoding="utf-8")
            replacements += count
    return [f"Replaced {replacements} unsupported invoke-polymorphic instruction(s) for smali 3.0.10"]


def patch_tree(decoded: Path) -> list[str]:
    changes = (
        patch_back_callbacks(decoded)
        + patch_window_manager(decoded)
        + patch_display_cutout(decoded)
        + patch_resource_configuration(decoded)
        + patch_device_policy_overlay(decoded)
        + patch_smali_tool_quirks(decoded)
    )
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
