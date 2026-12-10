# Motorola leap UI ports for custom AOSP ROMs

Workflow: **Actions → Motorola leap AOSP UI ports → Run workflow**

Default source: Motorola razr 60 ultra (`leap`), Android 17 build
`user-17-VVL35HV-18-7-1-ST10.3.1-36ffd6-release-keys`.

The default target in this repository is OnePlus 9R (`lemonades`) with an ARM64
AOSP-based Android 17 ROM such as Infinity-X. Other ROMs can be tried, but this
workflow performs build-time validation, not an on-device runtime test.

## What the workflow creates

| Artifact | Purpose | Installation |
|---|---|---|
| `leap-static-resources.zip` | Wallpapers, alarms, notifications, ringtones, UI sounds, fonts and all three boot animations | Extract and use the files manually; no root needed for wallpapers or user-selected sounds |
| `leap-aosp-media-magisk.zip` | Systemless alarms, notifications, ringtones and an AOSP-compatible static boot animation | Install as a module in Magisk or KernelSU, then reboot |
| `leap-live-wallpapers-magisk.zip` | Live-wallpaper engine, three phone wallpapers, framework dependencies, feature declarations and scoped permissions | Optional ARM64 AOSP module; Android 17 recommended |
| `leap-launcher-nonroot.zip` | Optional compatibility-patched and signed `Launcher3QuickStep` and `LauncherConfig` APKs | Extract, install both APKs as ordinary apps and select the home app; experimental |
| `leap-port-build-report.json` | Source, output sizes/hashes and limitations | Build provenance |
| `leap-source-hashes.json` | SHA-256 for every downloaded source file | Verification |
| `SHA256SUMS.txt` | Output checksums | Verification |

GitHub retains the artifacts for 14 days.

## Selective downloads—no firmware clone

The workflow downloads `all_files.txt` once, then downloads only paths approved in
`port_config/leap_port.json` through cgit's `plain/` HTTP endpoint. It does not run
`git clone`, `git fetch`, or a sparse Git checkout against the firmware repository.

The builder also:

- rejects absolute paths, parent traversal and unapproved source paths;
- caps individual and total downloads;
- validates APK, JAR, XML, JPEG, Ogg, font and boot-animation structure;
- rejects APKs whose `minSdkVersion` exceeds the selected target SDK;
- checks output ZIP integrity and generates SHA-256 hashes;
- keeps the keystore and intermediate signing files out of uploaded artifacts.

## Static resources: recommended first test

Extract `leap-static-resources.zip` on the target phone or a computer.

- **Wallpapers:** choose a JPG through the ROM's wallpaper picker or gallery.
- **Ringtones/notifications/alarms:** use Android's sound picker, or copy files into
  the corresponding user storage directory (`Ringtones`, `Notifications`, `Alarms`).
- **Fonts:** these are raw TTF/OTF files. Installing them system-wide requires target-ROM
  font overlays or another supported theme mechanism; copying the files alone does not
  register every font in Android.
- **Extra boot animations:** `clibootanimation.zip` is for the Razr cover display and
  `readyforbootanimation.zip` is for Ready For. They are supplied as resources but are
  deliberately not installed by the normal-phone media module.

Static files are the most portable output and do not depend on Motorola framework code.

## Media module

`leap-aosp-media-magisk.zip` contains only:

- `product/media/audio/alarms/`
- `product/media/audio/notifications/`
- `product/media/audio/ringtones/`
- `product/media/bootanimation.zip`

Install it in the **Magisk/KernelSU module manager**, not as a generic recovery ZIP.
Reboot after installation. It is systemless: disabling/removing the module and rebooting
restores the ROM's original files. The module requires SDK 35 or newer because that is
this project's supported AOSP target range.

Motorola's original `bootanimation.zip` uses `videodesc.txt` and MP4 files rather than
AOSP's `desc.txt` image format. The media module therefore generates a static AOSP boot
animation from Motorola's included 1224×2992 `sol.png`. The original MP4 animation is
preserved unchanged in `leap-static-resources.zip`; restoring animated playback would
require a target-ROM-specific video-capable boot-animation implementation or frame conversion.

Wallpapers, UI sounds and fonts are excluded from this module to avoid unexpected picker,
camera/UI sound and font-configuration changes.

## Live-wallpaper module

The default live-wallpaper package includes:

- Curious Jellyfish
- Delightful Pufferfish
- Drifting Turtle
- `MotoLiveWallpaper3`
- `com.motorola.motosignature.jar` and `moto-core_services.jar`
- their library declarations
- per-wallpaper feature declarations
- Motorola's scoped privileged-permission declaration for wallpaper control

The wallpaper APKs declare `minSdkVersion 35` and `targetSdkVersion 37`. SDK 35 is an
installation threshold, not proof of correct Android 15/16 behavior. **Android 17 is the
recommended target.**

1. Back up the ROM and keep ADB/recovery access available.
2. Do not combine this with another Motorola framework port.
3. Install `leap-live-wallpapers-magisk.zip` in Magisk or KernelSU.
4. Reboot and open the normal Android live-wallpaper picker.
5. Test both home and lock-screen behavior, screen rotation and repeated wallpaper changes.

The optional **cover wallpaper** input adds the three `_cli` packages. These are intended
for Razr cover-display integration and are experimental on a normal slab phone.

If the wallpaper does not appear or crashes, remove the module and collect logs before
retrying:

```sh
adb logcat -b all -d > leap-live-wallpaper-logcat.txt
adb shell dumpsys package com.motorola.livewallpaper3
```

## Optional non-root launcher

The launcher input is disabled by default because it is less portable than resources.
When enabled, the workflow:

1. downloads only `Launcher3QuickStep.apk` and `LauncherConfig.apk`;
2. removes privileged/shared-user manifest requirements using the repository's existing
   binary-manifest patcher;
3. marks optional libraries non-required;
4. zipaligns and signs both APKs;
5. verifies their signatures and inventories the patched manifests.

Extract `leap-launcher-nonroot.zip` and install the two APKs. Do **not** flash that ZIP as
a Magisk module. Select the launcher in Android's default-home settings.

This is a **basic-home candidate**, not full QuickStep integration. Recent-apps/gesture
integration and Motorola-specific features can remain unavailable. Full privileged
QuickStep support is ROM- and Android-version-specific and is not falsely labelled as a
universal working port by this workflow.

For signing, the workflow uses repository secrets `KEYSTORE_B64` and `KS_PASS` when they
are configured. Otherwise it creates a throwaway CI key. With a throwaway key, a later
build may need the old test launcher uninstalled before installation. Never upload a
private keystore as a build artifact.

## Android 16 non-root launcher build

Use **Actions → Motorola leap launcher Android 16 non-root → Run workflow**. This workflow
uses `user-16-VVL35HV-53-ST9.1-643c83-release-keys` and produces only
**`leap-launcher-android16.zip`** for Android 16/SDK 36. It does not build an Android 13+
package or patch the SDK declarations down to 33.

Compatibility fixes are applied independently to `classes.dex` and `classes2.dex`; resources
and other APK entries remain unchanged. Current fixes cover:

- unsupported `ApplicationInfo` back-callback methods;
- `WindowManager.getPossibleMaximumWindowMetrics()` using an API-30 singleton
  `getMaximumWindowMetrics()` fallback;
- `DisplayCutout.getRotated()` returning the original cutout, including taskbar calls;
- hidden `Configuration.windowConfiguration` reads using `DisplayMetrics`,
  `Display.getRotation()` and safe defaults;
- `SystemBarUtils.getStatusBarHeight()` using the public `status_bar_height` resource with
  a density-based fallback, including startup, back-animation and clock-layout call sites;
- privileged `DevicePolicyManager` managed/COPE checks and the Motorola AllApps enterprise
  overlay, which are removed for the non-root port to prevent `SecurityException`;
- one Motorola `invoke-polymorphic` instruction rewritten as `invokeWithArguments` so
  `classes2.dex` can be assembled successfully with the pinned smali tool.

These changes address the reported startup crashes and the privileged overlay failure, but
are not a guarantee of every
Motorola feature on every Android 16 ROM. Recents, gestures, freeform and rotation-specific
behaviour can be limited. Install only this Android 16 variant, keep another working home
launcher available, and collect logcat if another incompatibility appears.

## Updating the source or port contents

- Change `dump_branch` when manually running the workflow to use another `leap` build.
- Edit `port_config/leap_port.json` to add or remove exact source paths.
- Keep SystemUI, services, boot images, carrier components and lock-screen replacements
  out of generic modules. They are not drop-in AOSP resources.
- Run `python3 scripts/test_leap_ports.py` after changing the builder or configuration.

## Runtime recovery

If either module causes instability:

1. Disable/remove it from Magisk or KernelSU and reboot.
2. If the normal UI cannot start, use the module manager's safe mode or remove that one
   module directory through your existing recovery/ADB root method.
3. Restore the ROM backup if necessary.
4. Keep `leap-port-build-report.json` and a logcat with the issue report.

## Licensing

The repository contains automation, not the Motorola proprietary payload. CI downloads
and packages Motorola files on demand. Check the applicable firmware/app redistribution
terms before publishing artifacts or releases more broadly.
