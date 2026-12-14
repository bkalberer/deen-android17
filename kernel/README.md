# Kernel

- **Base.** [LineageOS/android_kernel_motorola_sdm632](https://github.com/LineageOS/android_kernel_motorola_sdm632)
  at the commit in `BASE_COMMIT`. This is the Moto G7 family 4.9 kernel; deen is msm8953.
- **`deen-android17.patch`** contains all changes, the new deen DTS files included.
- **`deen_defconfig`** is the full `.config`, starting from `msm8953-perf_defconfig`.
- **`build.sh`** clones the base commit, applies the patch, builds, and writes
  `build/kernel-out/Image.gz-dtb`.
- **`patchers/`** holds the scripts that made the source changes, kept as documentation; the
  patch already contains their output. Run them from the kernel tree, or set `KERNEL_DIR`.

## Debug code left in

- **`arch/arm64/kernel/head.S`: `deen_early_marker`.** Writes a short marker
  (`4.9-HDR-OK` / `4.9-entered`) into the pstore console zone at 0xef03f800 before the MMU is
  on. This proved the bootloader had jumped to the kernel during bring-up. It costs nothing and
  is harmless; delete the hunk if you prefer.
- **`deen_initdebug=1` (kernel/exit.c, ptrace.c, init/main.c).** Off by default. With it on the
  command line, PID 1's failed syscalls, console writes and exit backtrace go to dmesg.
- **`deen_hb`.** For the first 10 minutes it logs VM stats every 5 s. Together with the hung-task
  and lockup detectors (`DETECT_HUNG_TASK`, 30 s) it is there to catch the rare first-boot freeze.

## Configuration on top of msm8953-perf_defconfig

- **Touch, power and Wi-Fi.** `NT36xxx` touch, QPNP SMB charger and fuel gauge, prima/pronto
  Wi-Fi (built in), `OCEAN_DTB` (TFA98xx amp), Egistec fingerprint.
- **Debugging.** pstore and ramoops.
- **Needed by Android 17.**
  - BPF: `BPF_JIT`, `BPF_EVENTS` with `FTRACE` and `KPROBES`. Function tracers are off.
  - Cgroups: `BLK_CGROUP` and `CFQ_GROUP_IOSCHED`.
  - `CMA_AREAS=16`.
- **Turned off.** `RANDOMIZE_BASE`, `RELOCATABLE` and `COMPAT_VDSO`; DT overlays.
