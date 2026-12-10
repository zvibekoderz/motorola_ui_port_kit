#!/usr/bin/env python3
import tempfile
import unittest
from pathlib import Path

from patch_launcher_smali import (
    ALL_APPS_RELATIVE_CLASS,
    BACK_RELATIVE_CLASS,
    CONFIG_RELATIVE_CLASS,
    CUTOUT_RELATIVE_CLASS,
    POLICY_RELATIVE_CLASS,
    FRAMEWORK_REFERENCES,
    SYSTEM_PROXY_RELATIVE_CLASS,
    WINDOW_RELATIVE_CLASS,
    patch_tree,
)


BACK_SAMPLE = """.class public abstract Lcom/android/launcher3/compat/ApplicationInfoCompat;
.super Ljava/lang/Object;

.method public static isOnBackInvokedCallbackEnabled(Landroid/content/pm/ApplicationInfo;)Z
    .locals 0
    invoke-virtual {p0}, Landroid/content/pm/ApplicationInfo;->isOnBackInvokedCallbackEnabled()Z
    move-result p0
    return p0
.end method

.method public static setEnableOnBackInvokedCallback(Landroid/content/pm/ApplicationInfo;Z)V
    .locals 0
    invoke-virtual {p0, p1}, Landroid/content/pm/ApplicationInfo;->setEnableOnBackInvokedCallback(Z)V
    return-void
.end method

.method public static isInstantApp(Landroid/content/pm/ApplicationInfo;)Z
    .locals 0
    invoke-virtual {p0}, Landroid/content/pm/ApplicationInfo;->isInstantApp()Z
    move-result p0
    return p0
.end method
"""

WINDOW_SAMPLE = """.class public abstract Lcom/android/launcher3/compat/WindowManagerCompat;
.super Ljava/lang/Object;

.method public static getPossibleMaximumWindowMetrics(Landroid/view/WindowManager;I)Ljava/util/Set;
    .registers 2
    invoke-interface {p0, p1}, Landroid/view/WindowManager;->getPossibleMaximumWindowMetrics(I)Ljava/util/Set;
    move-result-object p0
    return-object p0
.end method

.method public static registerGlobalFreeformListener(Landroid/view/WindowManager;Landroid/app/GlobalFreeformChangeListener;)V
    .registers 2
    invoke-interface {p0, p1}, Landroid/view/WindowManager;->registerGlobalFreeformListener(Landroid/app/GlobalFreeformChangeListener;)V
    return-void
.end method

.method public static unregisterGlobalFreeformListener(Landroid/view/WindowManager;Landroid/app/GlobalFreeformChangeListener;)V
    .registers 2
    invoke-interface {p0, p1}, Landroid/view/WindowManager;->unregisterGlobalFreeformListener(Landroid/app/GlobalFreeformChangeListener;)V
    return-void
.end method
"""

CUTOUT_SAMPLE = """.class public abstract Lcom/android/launcher3/compat/DisplayCutoutCompat;
.super Ljava/lang/Object;

.method public static getRotated(Landroid/view/DisplayCutout;IIII)Landroid/view/DisplayCutout;
    .registers 5
    invoke-virtual {p0, p1, p2, p3, p4}, Landroid/view/DisplayCutout;->getRotated(IIII)Landroid/view/DisplayCutout;
    move-result-object p0
    return-object p0
.end method
"""

CONFIG_SAMPLE = """.class public abstract Lcom/android/launcher3/compat/ResConfigurationCompat;
.super Ljava/lang/Object;

.method public static getWcActivityType(Landroid/app/ActivityManager$RunningTaskInfo;)I
    .locals 0
    iget-object p0, p0, Landroid/app/ActivityManager$RunningTaskInfo;->configuration:Landroid/content/res/Configuration;
    iget-object p0, p0, Landroid/content/res/Configuration;->windowConfiguration:Landroid/app/WindowConfiguration;
    invoke-virtual {p0}, Landroid/app/WindowConfiguration;->getActivityType()I
    move-result p0
    return p0
.end method

.method public static getWcBounds(Landroid/content/res/Configuration;)Landroid/graphics/Rect;
    .locals 0
    iget-object p0, p0, Landroid/content/res/Configuration;->windowConfiguration:Landroid/app/WindowConfiguration;
    invoke-virtual {p0}, Landroid/app/WindowConfiguration;->getBounds()Landroid/graphics/Rect;
    move-result-object p0
    return-object p0
.end method

.method public static getWcWindowingMode(Landroid/app/ActivityManager$RunningTaskInfo;)I
    .locals 0
    iget-object p0, p0, Landroid/app/ActivityManager$RunningTaskInfo;->configuration:Landroid/content/res/Configuration;
    iget-object p0, p0, Landroid/content/res/Configuration;->windowConfiguration:Landroid/app/WindowConfiguration;
    invoke-virtual {p0}, Landroid/app/WindowConfiguration;->getWindowingMode()I
    move-result p0
    return p0
.end method

.method public static getWindowConfiguration(Landroid/content/res/Resources;)Landroid/app/WindowConfiguration;
    .locals 0
    invoke-virtual {p0}, Landroid/content/res/Resources;->getConfiguration()Landroid/content/res/Configuration;
    move-result-object p0
    iget-object p0, p0, Landroid/content/res/Configuration;->windowConfiguration:Landroid/app/WindowConfiguration;
    return-object p0
.end method
"""

PROXY_SAMPLE = """.class public Lcom/android/quickstep/util/SystemWindowManagerProxy;
.super Ljava/lang/Object;

.method public getCurrentBounds(Landroid/content/Context;)Landroid/graphics/Rect;
    .locals 0
    invoke-virtual {p1}, Landroid/content/Context;->getResources()Landroid/content/res/Resources;
    move-result-object p0
    invoke-static {p0}, Lcom/android/launcher3/compat/ResConfigurationCompat;->getWindowConfiguration(Landroid/content/res/Resources;)Landroid/app/WindowConfiguration;
    move-result-object p0
    invoke-virtual {p0}, Landroid/app/WindowConfiguration;->getMaxBounds()Landroid/graphics/Rect;
    move-result-object p0
    return-object p0
.end method

.method public getRotation(Landroid/content/Context;)I
    .locals 0
    invoke-virtual {p1}, Landroid/content/Context;->getResources()Landroid/content/res/Resources;
    move-result-object p0
    invoke-static {p0}, Lcom/android/launcher3/compat/ResConfigurationCompat;->getWindowConfiguration(Landroid/content/res/Resources;)Landroid/app/WindowConfiguration;
    move-result-object p0
    invoke-virtual {p0}, Landroid/app/WindowConfiguration;->getRotation()I
    move-result p0
    return p0
.end method

.method protected getStatusBarHeight(Landroid/content/Context;ZI)I
    .locals 0
    invoke-static {p1}, Lcom/android/internal/policy/SystemBarUtils;->getStatusBarHeight(Landroid/content/Context;)I
    move-result p0
    return p0
.end method
"""

POLICY_SAMPLE = """.class public abstract Lcom/android/launcher3/compat/DevicePolicyManagerCompat;
.super Ljava/lang/Object;

.method public static isCope(Landroid/app/admin/DevicePolicyManager;)Z
    .locals 0
    invoke-virtual {p0}, Landroid/app/admin/DevicePolicyManager;->isOrganizationOwnedDeviceWithManagedProfile()Z
    move-result p0
    return p0
.end method

.method public static isDeviceManaged(Landroid/app/admin/DevicePolicyManager;)Z
    .locals 0
    invoke-virtual {p0}, Landroid/app/admin/DevicePolicyManager;->isDeviceManaged()Z
    move-result p0
    return p0
.end method

.method public static isDeviceManagedOrCope(Landroid/app/admin/DevicePolicyManager;)Z
    .locals 0
    const/4 p0, 0x1
    return p0
.end method

.method public static isDeviceManagedOrCope(Landroid/content/Context;)Z
    .locals 0
    const/4 p0, 0x1
    return p0
.end method
"""

ALL_APPS_SAMPLE = """.class public abstract Lcom/motorola/launcher3/allapps/overlay/AllAppsApi;
.super Ljava/lang/Object;

.method public static getAllAppsOverlayPkg(Landroid/content/Context;)Ljava/lang/String;
    .locals 0
    const-string p0, "overlay"
    return-object p0
.end method

.method public static isDeviceManagedOrCope(Landroid/content/Context;)Z
    .locals 0
    invoke-virtual {p0}, Landroid/app/admin/DevicePolicyManager;->isDeviceManaged()Z
    move-result p0
    return p0
.end method

.method public static loadAllAppsOverlayConfig(Landroid/content/Context;)V
    .locals 0
    return-void
.end method
"""


class LauncherSmaliTests(unittest.TestCase):
    def test_framework_compatibility_methods_are_neutralized(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            back = root / "smali" / BACK_RELATIVE_CLASS
            window = root / "smali" / WINDOW_RELATIVE_CLASS
            cutout = root / "smali" / CUTOUT_RELATIVE_CLASS
            config = root / "smali" / CONFIG_RELATIVE_CLASS
            proxy = root / "smali" / SYSTEM_PROXY_RELATIVE_CLASS
            policy = root / "smali" / POLICY_RELATIVE_CLASS
            all_apps = root / "smali_classes2" / ALL_APPS_RELATIVE_CLASS
            for target in (back, window, cutout, config, proxy, policy, all_apps):
                target.parent.mkdir(parents=True, exist_ok=True)
            back.write_text(BACK_SAMPLE, encoding="utf-8")
            window.write_text(WINDOW_SAMPLE, encoding="utf-8")
            cutout.write_text(CUTOUT_SAMPLE, encoding="utf-8")
            config.write_text(CONFIG_SAMPLE, encoding="utf-8")
            proxy.write_text(PROXY_SAMPLE, encoding="utf-8")
            policy.write_text(POLICY_SAMPLE, encoding="utf-8")
            all_apps.write_text(ALL_APPS_SAMPLE, encoding="utf-8")
            caller = root / "smali/com/example/Caller.smali"
            caller.parent.mkdir(parents=True)
            caller.write_text(
                "invoke-virtual {v1, v0, v2, p0, p3}, "
                "Landroid/view/DisplayCutout;->getRotated(IIII)Landroid/view/DisplayCutout;\n"
                "iget-object p0, p0, Landroid/content/res/Configuration;"
                "->windowConfiguration:Landroid/app/WindowConfiguration;\n"
                "invoke-static {p1}, Lcom/android/internal/policy/SystemBarUtils;"
                "->getStatusBarHeight(Landroid/content/Context;)I\n"
                "invoke-polymorphic {p0, p1}, Ljava/lang/invoke/MethodHandle;"
                "->invoke([Ljava/lang/Object;)Ljava/lang/Object;, ([Ljava/lang/Object;)Ljava/lang/Object;\n",
                encoding="utf-8",
            )
            changes = patch_tree(root)
            self.assertEqual(len(changes), 16)
            back_patched = back.read_text(encoding="utf-8")
            window_patched = window.read_text(encoding="utf-8")
            cutout_patched = cutout.read_text(encoding="utf-8")
            config_patched = config.read_text(encoding="utf-8")
            proxy_patched = proxy.read_text(encoding="utf-8")
            policy_patched = policy.read_text(encoding="utf-8")
            all_apps_patched = all_apps.read_text(encoding="utf-8")
            self.assertIn("const/4 v0, 0x0", back_patched)
            self.assertIn("return-void", back_patched)
            self.assertIn("isInstantApp", back_patched)
            self.assertIn("getMaximumWindowMetrics", window_patched)
            self.assertIn("Collections;->singleton", window_patched)
            self.assertIn("return-object p0", cutout_patched)
            self.assertIn("getDefaultWindowConfiguration", config_patched)
            self.assertIn("getDisplayMetrics", proxy_patched)
            self.assertIn("getDefaultDisplay", proxy_patched)
            self.assertIn("status_bar_height", config_patched)
            self.assertIn("ResConfigurationCompat;->getStatusBarHeight", proxy_patched)
            self.assertIn("const/4 p0, 0x0", policy_patched)
            self.assertIn('const-string p0, ""', all_apps_patched)
            self.assertIn(
                "invoke-static {v1, v0, v2, p0, p3}, Lcom/android/launcher3/compat/DisplayCutoutCompat;",
                caller.read_text(encoding="utf-8"),
            )
            self.assertIn("invokeWithArguments", caller.read_text(encoding="utf-8"))
            all_patched = (
                back_patched + window_patched + cutout_patched + config_patched
                + proxy_patched + policy_patched + all_apps_patched
                + caller.read_text(encoding="utf-8")
            )
            for reference in FRAMEWORK_REFERENCES:
                self.assertNotIn(reference, all_patched)

    def test_missing_class_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(RuntimeError):
                patch_tree(Path(temporary))


if __name__ == "__main__":
    unittest.main()
