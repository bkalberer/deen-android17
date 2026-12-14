# Installing

> This wipes your data, turns off data encryption and sets SELinux to permissive.
> Read [status.md](status.md) first. You need an unlocked bootloader.

## Layout used here

deen is an A/B device. This guide keeps **TWRP on slot a** (stock Android 10 / 3.18 kernel boot) and
puts **Android 17 on slot b**. TWRP on slot a is your rescue system: whenever slot b fails to boot,
the bootloader falls back to slot a.

```
slot a: boot_a = TWRP            (untouched by this guide)
slot b: boot_b = 4.9 kernel + Pixel Experience ramdisk (only used for recovery boots)
        vendor_b = Pixel Experience 12.1 vendor + this repo's changes
        system_b = LineageOS 24 GSI, patched by system/patch-gsi.sh
```

## 0. Base system

1. Install the **Pixel Experience 12.1** ROM (see [sources.md](sources.md)) on slot b, following its own instructions.
2. Boot it once.
3. Put TWRP on slot a and boot it, from fastboot:
   ```sh
   fastboot flash boot_a twrp-deen-3.7.0_9.0.img
   fastboot --set-active=a
   fastboot reboot
   ```
   Name `boot_a` explicitly. The TWRP thread's `fastboot flash boot` writes the *active* slot,
   which may be b. You can try it first without writing anything: `fastboot boot twrp-deen-3.7.0_9.0.img`.
4. Back up `vendor_b` and `boot_b` exactly as described in [sources.md](sources.md#getting-the-raw-images).

## 1. Build machine

Use Linux or WSL2 (Ubuntu tested). Install the packages:

```sh
sudo apt install python3 e2fsprogs android-sdk-libsparse-utils patch zip git device-tree-compiler \
                 erofs-utils openssl binutils-aarch64-linux-gnu binutils-arm-linux-gnueabi
```

You also need:
- **Android clang 12.0.7** (`r416183b1`, from AOSP prebuilts) for the kernel and `deen_init1`. Set `CLANG_DIR=/path/to/clang/bin`.
- **GNU make 4.3.** make 4.4 breaks this kernel tree.
- **`avbtool.py`** from AOSP `external/avb`, for the virt APEX. Set `AVBTOOL=/path/to/avbtool.py`.

## 2. Build

```sh
kernel/build.sh
boot/mkboot.sh stock_boot.img build/kernel-out/Image.gz-dtb build/boot.img

vendor/tools/fetch_capri.sh capri
vendor/tools/prepare.py --stock-vendor stock_vendor.img --river-vendor river_vendor.img \
    --vndk30-apex lineage-24.0-20261210-UNOFFICIAL-EXT4-arm64_buN4.img --capri-dir capri \
    --out build/payload
installer/make-zip.sh build/payload build/boot.img build/deen-a17-slot_b.zip

system/patch-gsi.sh lineage-24.0-20261210-UNOFFICIAL-EXT4-arm64_buN4.img build/system.img
```

`prepare.py` ends with `OK: 187 files verified`. If it reports mismatches, an input is the wrong
build: see [sources.md](sources.md).

The zip and `build/system.img` contain proprietary files from your downloads. Don't share them.

## 3. Flash

1. Boot TWRP (slot a). **Format data**: Wipe > Format Data > type `yes`. The Pixel Experience
   userdata is encrypted, the new fstab mounts it unencrypted, and the zip needs a writable
   `/sdcard` for its backup. Then restart TWRP so it sees the fresh `/data`. With slot a active,
   Reboot > System boots TWRP again; Moto's bootloader ignores "reboot recovery".
2. Push the zip and flash it:
   ```sh
   adb push build/deen-a17-slot_b.zip /sdcard/
   ```
   In TWRP, go to Install and choose the zip. The zip:
   - backs up `vendor_b` and `boot_b` to `/sdcard/deen-backup/`;
   - checks that `vendor_b` is the Pixel Experience 12.1 vendor;
   - installs 187 files and flashes `boot.img` to `boot_b`.

   `slot_b` in the file name selects the target slot.
3. **Copy the backups to your PC** (the first Android boot doesn't delete them, but a later
   format would):
   ```sh
   adb pull /sdcard/deen-backup
   ```
4. Reboot to the bootloader, then flash the system image and select slot b:
   ```sh
   adb reboot bootloader
   fastboot flash system_b build/system.img
   fastboot --set-active=b
   fastboot reboot
   ```

The first boot compiles apps and takes **3 to 6 minutes**. If the screen has been frozen for more
than 10 minutes, hold power for about 10 s to force a restart (see the freeze note in
[status.md](status.md)).

## Updating

- **Kernel only:** rebuild `boot.img`, then flash it from TWRP:
  `dd if=boot.img of=/dev/block/bootdevice/by-name/boot_b`.
  Do not use `fastboot boot` to test kernels: see [status.md](status.md).
- **New GSI build:**
  - `patch-gsi.sh` checks what it patches (the bpfloader entry, libui patterns) and stops if a
    build differs. Run it on the new image, then `fastboot flash system_b` it.
  - With a dirty flash (keeping data) the setup wizard doesn't run again, so microG/GApps choices
    stay as they were.
