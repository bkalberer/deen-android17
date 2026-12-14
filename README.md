# Android 17 on the Motorola One (deen)

LineageOS 24 (Android 17) GSI running on the Motorola One / XT1941 "deen" (Snapdragon 625, msm8953),
on a Linux **4.9** kernel ported from the LineageOS Moto G7 (sdm632) tree.

The phone shipped with Android 10 on a 3.18 kernel, which current Android can't use. This repo has:

| Part | What it is |
|---|---|
| [`kernel/`](kernel/) | A patch onto LineageOS `android_kernel_motorola_sdm632` with the deen device tree, drivers and backports Android 17 needs. Also the defconfig and build script. |
| [`boot/`](boot/) | Scripts that build `boot.img` from your stock boot image and the new kernel. |
| [`vendor/`](vendor/) | The vendor-partition changes, as patches, our own files and extraction scripts. |
| [`system/`](system/) | Scripts that make the stock LineageOS 24 GSI boot on deen: a first-stage init, plus small binary patches. |
| [`installer/`](installer/) | A TWRP zip that backs up `vendor` and then installs the vendor files and `boot.img`. |

**This repository contains no Motorola, Qualcomm or Google binaries.** You download the firmware
yourself, and `vendor/tools/prepare.py` extracts and patches it. Every resulting file is checked
against the md5 it has on a working phone. See [NOTICE.md](NOTICE.md).

## Status

Working: Wi-Fi, Bluetooth, GPS, sensors, all three cameras (rear with autofocus, front, depth) and
rear flash, fingerprint (unlock, and swipe for notifications), speaker audio, hardware video
encode/decode, brightness, charging (PC and wall), and USB (adb, MTP, the USB preferences screen).

Untested: calls, SMS and mobile data (no SIM was inserted), PTP, NFC, OTG.

Read [docs/status.md](docs/status.md) before installing. In short:
- **SELinux is permissive.**
- **Data encryption is off.**
- There is an occasional freeze on first boot.
- The UI is noticeably slower than on Android 10.

## Quick start

1. Read [docs/install.md](docs/install.md) all the way through.
2. Collect the inputs listed in [docs/sources.md](docs/sources.md).
3. Build, on Linux or WSL:
   ```sh
   kernel/build.sh                                    # -> build/kernel-out/Image.gz-dtb
   boot/mkboot.sh stock_boot.img build/kernel-out/Image.gz-dtb build/boot.img
   vendor/tools/prepare.py --stock-vendor stock_vendor.img --river-vendor river_vendor.img \
       --vndk30-apex lineage24.img --capri-dir capri --out build/payload
   installer/make-zip.sh build/payload build/boot.img build/deen-a17.zip
   system/patch-gsi.sh lineage24.img build/system.img
   ```
4. Flash from TWRP and fastboot as described in [docs/install.md](docs/install.md).

If something breaks, see [docs/recovery.md](docs/recovery.md). [docs/how-it-works.md](docs/how-it-works.md)
explains what each fix is and why it's needed.

## Credits

This builds on other people's work:
- **eyzner** for the LineageOS 24 GSI builds;
- **TrebleDroid / phhusson** for the GSI patches, including the old-kernel fixes the 20261210 build carries;
- **LineageOS** for Android and the Moto G7 (sdm632) 4.9 kernel this port starts from;
- the author of the **Pixel Experience 12.1** build for deen, whose vendor and boot image are the base here;
- the **TWRP** maintainers for deen.

## License

Our own code (scripts, `deen_init1`, the lights HAL, the gui shim) is Apache-2.0. The kernel patch
is GPL-2.0, like the kernel it applies to. See [LICENSE](LICENSE) and [LICENSES/](LICENSES/).
