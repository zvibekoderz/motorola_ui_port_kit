#!/usr/bin/env python3
import tempfile
import unittest
from pathlib import Path

from patch_launcher_smali import FRAMEWORK_REFERENCES, RELATIVE_CLASS, patch_tree


SAMPLE = """.class public abstract Lcom/android/launcher3/compat/ApplicationInfoCompat;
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


class LauncherSmaliTests(unittest.TestCase):
    def test_back_callback_methods_are_neutralized(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "smali" / RELATIVE_CLASS
            target.parent.mkdir(parents=True)
            target.write_text(SAMPLE, encoding="utf-8")
            changes = patch_tree(root)
            self.assertEqual(len(changes), 2)
            patched = target.read_text(encoding="utf-8")
            self.assertIn("const/4 v0, 0x0", patched)
            self.assertIn("return-void", patched)
            self.assertIn("isInstantApp", patched)
            for reference in FRAMEWORK_REFERENCES:
                self.assertNotIn(reference, patched)

    def test_missing_class_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaises(RuntimeError):
                patch_tree(Path(temporary))


if __name__ == "__main__":
    unittest.main()
