# Inputs you need

`prepare.py` checks every output file by md5. Inputs from a different build will fail that check,
and it writes nothing.

| Input | Exact build | Used for |
|---|---|---|
| **Pixel Experience 12.1 ROM** (vendor + boot) | `PixelExperience_Plus_deen-12.1-20220704-1434-UNOFFICIAL.zip` (product name `aosp_deen`, Android 12L), vendor `ro.vendor.build.id=SQ3A.220605.009.A1`, VNDK 32, built 2022-07-04 | Base `vendor_b` and `boot_b`. Most of vendor is used as-is. |
| **Moto G7 (river) firmware** | `TIMBR_RIVER_QPUS30.52-33-11` (Android 10, kernel 4.9) | Camera stack, OMX video, chromatix, gpu mapper |
| **Moto G10 (capri) audio HAL** | `msi-user-11-RRBS31.Q1-3-58-16-f94c93-release-keys`, 3 files, from the public dump at dumps.tadiphone.dev | audio@6.0 and effect@6.0 HAL implementations |
| **LineageOS 24 GSI** | eyzner `lineage-24.0-20261210-UNOFFICIAL-EXT4-arm64_buN4.img` (arm64, A/B, **EXT4**; the EROFS build can't be used, 4.9 has no EROFS) | The system image, and its `com.android.vndk.v30.apex` (audio 6.0 interface libs, `libmedia_helper`) |
| **TWRP** for deen | Vhmit's unofficial `twrp-deen-3.7.0_9.0.img` (tested). 3.6.1 also worked. | Install, backups |

- Pixel Experience 12.1: https://sourceforge.net/projects/moto-one-deen/files/PixelExperience-12/
  (`PixelExperience_Plus_deen-12.1-20220704-1434-UNOFFICIAL.zip`, 1.1 GB, sha256
  `17d254bc2553f326c181636a3408399231299094bd4bb82ac485ed1cd5df5af4`). SourceForge only serves it
  to a browser. Keep a copy: nothing here can be rebuilt without this exact build.
- LineageOS 24 GSI: https://github.com/eyzner/LineageOS-GSI/releases/tag/lineage-24.0-20261210
  (`.img.xz`, sha256 `ba4dceea7c5275c2bb3769bb171f6c3a5df676f22de19a9c0a75bc14b168b02b`; `xz -dk` it)
- TWRP: https://xdaforums.com/t/twrp-3-7-0-9-0-unofficial-for-motorola-one-deen.4802102/
  (`twrp-deen-3.7.0_9.0.img`, 24.7 MB, sha256
  `b519fec830b0f14ca47282292592d866c61e98aba7fce9a8f2b360fd8af252b7`; the image only, not the installer zip)
- River firmware: https://mirrors-obs-2.lolinet.com/firmware/lenomola/2019/river/official/TIMBR/
  (`XT1962-4_RIVER_RETBR_10_QPUS30.52-33-11_cid50_subsidy-DEFAULT_regulatory-DEFAULT_CFC.xml.zip`,
  2.26 GB, sha256 `d24faceb72a31b9abfc998b7df2437f081bd0afe5c644f3a2f6e3be91c6f59ba`). lolinet moves old
  firmware to this archive mirror and deletes it after about six years, so keep a copy.
- Capri files: `vendor/tools/fetch_capri.sh capri` downloads them.

## Getting the raw images

**Stock vendor and boot.** Take them straight from the ROM zip:

```sh
vendor/tools/payload_extract.py PixelExperience_Plus_deen-12.1-20220704-1434-UNOFFICIAL.zip . vendor boot
mv vendor.img stock_vendor.img; mv boot.img stock_boot.img
```

Expected sha256: `stock_vendor.img` `b1a4651c0dddbb80778cda53bb9983068667f98e6eebd6c6d8df57a7fa7adc92`,
`stock_boot.img` `68fbc85c87b48654418d3ed681601902e7b3fe4eb8aae8a5bbab6e852e3c2ceb`.

Or pull them off a phone that has the ROM on slot b, from TWRP:

```sh
adb shell dd if=/dev/block/bootdevice/by-name/vendor_b of=/sdcard/stock_vendor.img bs=4194304
adb shell dd if=/dev/block/bootdevice/by-name/boot_b   of=/sdcard/stock_boot.img   bs=4194304
adb pull /sdcard/stock_vendor.img
adb pull /sdcard/stock_boot.img
```

Keep both files. They are also your way back (see recovery.md). A `boot_b` pulled from a phone
where TWRP was installed into the boot image also works: `boot/mkboot.sh` then gives that TWRP
adb over USB on 4.9. With the ROM's own boot image, recovery on slot b has no adb, so use TWRP on
slot a for recovery work (as install.md does).

**River vendor.** The firmware zip contains `vendor.img_sparsechunk.*` files. Join them:

```sh
simg2img vendor.img_sparsechunk.* river_vendor.img
```

Sparse images are fine as inputs; `prepare.py` converts them itself. The joined image starts with a
128 KiB Motorola `MOT_PIV` header before the ext4 filesystem; `prepare.py` skips that too.

## Why each third-party file

- **River camera stack.** Deen's own camera libraries talk to the 3.18 kernel's camera ABI, which
  the 4.9 camera_v2 driver doesn't speak. River (Moto G7) uses the same SoC family on 4.9.
  Deen's sensor tuning for ov13855 (rear), gc2375 (depth) and the dw9714a focus actuator is
  converted into the river layout by `conv.py`, `gcport.py` and `conv_act.py`.
- **River OMX.** Deen's OMX libraries use the 3.18 V4L2 control numbering. River's have the same
  dependencies and use the 4.9 numbering.
- **Capri audio 6.0.** Android 17's audio HAL client needs HIDL audio 6.0 or newer, but the
  aosp_deen vendor only has 4.0.
- **VNDK v30 `libmedia_helper`.** The v32 one lacks the type tables the capri HAL needs. It is
  loaded under the name `libmedia_helpe3.so` so it doesn't clash.
