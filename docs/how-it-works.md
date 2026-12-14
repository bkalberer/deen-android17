# How it works

Android 17 needs things that neither deen's 3.18 kernel nor its Android 10/12 vendor provide. Each
fix below names the file that makes it.

## Boot chain

- **Kernel.**
  - LineageOS Moto G7 (sdm632) 4.9 tree, plus a deen device tree: `msm8953-deen-min.dts`, `-camera.dtsi`, `-panel.dtsi`.
  - The DT keeps stock deen's reserved firmware regions, panel (nova 586), touch (novatek), battery profiles and camera rails.
  - Moto's bootloader only jumps to the kernel if the appended DTB has `model="deen"`, no
    `qcom,msm-name`, and free padding (`dtc -p 4096`).
- **Ramdisk.**
  - deen boots as legacy system-as-root (`skip_initramfs`), so the ramdisk only matters for recovery-style boots.
  - `boot/ramdisk_usb.py` adds a USB configfs gadget, because 4.9 has no `android_usb`.
- **First-stage init.**
  - Android 17's `/system/bin/init` no longer contains first-stage init; real devices run it from the ramdisk.
  - `system/deen_init1/deen_init1.c` is a small static program, installed as the GSI's `/init`. It:
    - mounts `/dev`, `/proc`, `/sys`, selinuxfs and `/metadata` (as tmpfs, since deen has no metadata partition);
    - mounts the DT fstab partitions (`vendor`, `oem`);
    - execs `init selinux_setup`.

## Kernel backports (kernel/deen-android17.patch)

The scripts in `kernel/patchers/` produced these changes; the patch already contains them.

| Script | Why |
|---|---|
| `wipeonfork.py` | bionic needs `MADV_WIPEONFORK` |
| `nlmsg_xperms.py` | Android 17 SELinux policy uses nlmsg extended perms; the 4.9 parser rejected the policy |
| `cpuset_v2.py` | init mounts cpuset with `cpuset_v2_mode` |
| `bpf_kallsyms.py`, `bpf_ids.py` | bpf_jit_kallsyms sysctl and the BPF object-ID API (4.13) |
| `bpf_lru_alias.py`, `bpf_lpm_alias.py` | accept LRU_HASH / LPM_TRIE maps as plain hash maps |
| `gpu_mem_tp.py` | `gpu_mem_total` tracepoint (libmeminfo aborts without it) |
| `media_compat.py` | 3.18-style `MEDIA_IOC_ENUM_ENTITIES` for Moto's camera daemon/libraries |
| `flash_split.py` | separate front/rear flash LED nodes |
| `tfa_quat.py` | TFA9874 speaker amp on the QUAT MI2S interface |
| `smbchg_typec.py` | wall chargers got a 0 mA limit because Type-C detection never resolves on deen |
| `deen_dualrole.py` | a UFP-only dual_role port so the USB HAL enables the USB preferences screen |
| `deen_hb.py` | 10-minute boot heartbeat (VM stats) to diagnose the first-boot freeze |
| `initdebug.py` | `deen_initdebug=1` traces PID 1 syscalls/exits to dmesg (off by default) |

## System image (system/patch-gsi.sh)

- **Trim.** `trim-microg.txt` drops what deen doesn't use: VNDK snapshots other than v32, the
  setup wizard's Google apps option (GMS APEX, Play Store) and non-Qualcomm IMS. That saves about
  600 MB; without it the 20261210 contents (2.9 GB) don't fit the 2.68 GB partition.
- **Size.** The GSI is larger than deen's 2.5 GiB system partition and has no free inodes.
  `gsirebuild.py` copies it into a fresh ext4 of the right size, keeping owners, modes and
  xattrs. `verify.py` then compares the two images.
- **`blpatch.sh`.** One BPF program needs ringbuf (kernel 5.8), so the platform bpfloader is told
  it isn't critical.
- **`uipatch.py`.** Some builds' libui skips the HIDL gralloc mappers on API > 35, but vendor only
  has mapper 2.1. It finds those checks by pattern; 20261210 has none, so it changes nothing.
- **`mkvirt.sh`.** `com.android.virt.apex` is EROFS, which 4.9 can't mount, and system_server needs
  a jar inside it. It is rebuilt as ext4 with its own AVB key. The original APK signature block is
  kept: system-partition APEX certificates are read without digest checks.

## Vendor (vendor/)

All 190 changed files are listed in `vendor/manifests/install.tsv` with md5, owner, mode, SELinux
label and the recipe that builds them.

**Text patches (`vendor/patches/`).**

| Patch | Change |
|---|---|
| `build.prop` | `ro.vendor.km.*` |
| fstab | encryption off |
| `init.target.rc` | qcamerasvr disabled |
| VINTF manifest | audio 4.0 → 6.0 |
| `init.mmi.usb.rc` | Moto's lines that blank `persist.sys.usb.config` commented out (adb vanished after boot, PC charging stuck at 100 mA) |
| `vendor_sepolicy.cil` | 32.0 compat attributes for Android 17 types |

**Binary patches (in `prepare.py`).**
- **Keymaster.** QTI keymaster reads the *system* Android version and patch level, then refuses to
  match the boot header. Its property names are renamed to `ro.vendor.km.*`.
- **Fingerprint HAL.**
  - The Egis HAL only runs its swipe-navigation task after a Moto-specific command the GSI never
    sends. Two instructions are patched.
  - `zz-deen.rc` makes the driver's sysfs navigation files writable by the HAL.
- **`libmot_gpu_mapper`.** Re-linked against our `libgui_shimdn.so` (`vendor/hals/gui_shim`).
- **Audio 6.0.** The capri audio 6.0 HAL loads the VNDK-v30 `libmedia_helper` under the name
  `libmedia_helpe3.so`.

**Tethering APEX.** Nothing needed with the 20261210 GSI: it carries TrebleDroid's old-kernel
fixes, so these files warn and continue instead of aborting on 4.9. Earlier builds needed patched
copies bind-mounted from vendor; the patchers are kept in `system/tools/` for reference.

| File | Patch (older GSIs only) | Why |
|---|---|---|
| `netbpfload` | `nbl_patch.py` | kernel-version gates |
| `libnetd_updatable` | `nu_patch.py` | kernel-version gates |
| `libservice-connectivity` | `sc_patch.py` | aborts when BPF ringbuf is missing |

**`zz-deen.rc` (`vendor/overlay`).**
- USB configfs gadget with Windows OS descriptors, and per-mode product IDs (MTP needs them on Windows).
- ACDB audio calibration paths.
- Bind mounts for the files above.
- Camera aux exposure.
- Touch boost: CPUs at 1.4 GHz or more for 120 ms after each touch (the vendor's own boost never applies).

**Our own HALs.**
- `vendor/hals/lights`: Android 17 has no HIDL lights fallback, so this is a minimal AIDL ILights
  service in C against libbinder_ndk.
- `vendor/hals/gui_shim`: the symbols river's camera stack expects from `libgui_vendor`.

## Cameras

Moto's 3.18 camera libraries don't match the 4.9 camera_v2 ABI, so the river (G7) camera stack is
used instead. The deen sensor data is converted into river's struct layout:
- `conv.py`: ov13855 and gc2375, using river's ov12a10 as the template;
- `gcport.py`: moves gc2375's exposure code across;
- `conv_act.py`: the dw9714a actuator, using river's dw9763 as the template.
