#!/usr/bin/env python3
import tempfile
import unittest
from pathlib import Path

from patch_launcher_smali import (
    BACK_RELATIVE_CLASS,
    FRAMEWORK_REFERENCES,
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


class LauncherSmaliTests(unittest.TestCase):
    def test_framework_compatibility_methods_are_neutralized(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            back = root / "smali" / BACK_RELATIVE_CLASS
            window = root / "smali" / WINDOW_RELATIVE_CLASS
            back.parent.mkdir(parents=True, exist_ok=True)
            window.parent.mkdir(parents=True, exist_ok=True)
            back.write_text(BACK_SAMPLE, encoding="utf-8")
            window.write_text(WINDOW_SAMPLE, encoding="utf-8")
            changes = patch_tree(root)
            self.assertEqual(len(changes), 5)
            back_patched = back.read_text(encoding="utf-8")
            window_patched = window.read_text(encoding="utf-8")
            self.assertIn("const/4 v0, 0x0", back_patched)
            self.assertIn("return-void", back_patched)
            self.assertIn("isInstantApp", back_patched)
            self.assertIn("getMaximumWindowMetrics", window_patched)
            self.assertIn("Collections;->singleton", window_patched)
            for reference in FRAMEWORK_REFERENCES:
                self.assertNotIn(reference, back_patched + window_patched)

    def test_missing_class_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(RuntimeError):
                patch_tree(Path(temporary))


if __name__ == "__main__":
    unittest.main()
