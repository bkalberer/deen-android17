# Recovery

TWRP stays on slot a and is never touched by this guide. If slot b fails to boot, Moto's
bootloader falls back to slot a by itself. You can also force it:

```sh
fastboot --set-active=a
fastboot reboot
```

## Restore the vendor or boot partition

The installer zip stores full images in `/sdcard/deen-backup/` before writing anything. You should
also have the copies you pulled to your PC. From TWRP:

```sh
adb push vendor_b-YYYYMMDD-HHMMSS.img /tmp/
adb shell dd if=/tmp/vendor_b-YYYYMMDD-HHMMSS.img of=/dev/block/bootdevice/by-name/vendor_b bs=4194304
adb push boot_b-YYYYMMDD-HHMMSS.img /tmp/
adb shell dd if=/tmp/boot_b-YYYYMMDD-HHMMSS.img of=/dev/block/bootdevice/by-name/boot_b bs=4194304
```

`/tmp` in TWRP is RAM, and the vendor image is 512 MiB. If push fails, write straight from
`/sdcard` instead.

## Back to the Pixel Experience 12.1 ROM

1. Restore `stock_vendor.img` and `stock_boot.img` from [sources.md](sources.md) as above.
2. Reflash the ROM's system image to `system_b`.
3. Format data. Pixel Experience expects encrypted userdata.

## A kernel that doesn't boot

- If the new kernel hangs, the bootloader falls back to slot a (TWRP). Then:
  1. `dd` your previous `boot.img` to `boot_b`;
  2. `fastboot --set-active=b`.
- After a crash or freeze, the previous kernel log is in `/sys/fs/pstore/console-ramoops*`. Read
  it from Android with `adb root`, or from TWRP if its kernel maps the same ramoops region.
