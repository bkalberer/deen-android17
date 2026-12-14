# Status and known issues

Tested on an XT1941-3 with LineageOS 24 microG GSI, kernel 4.9.

## Hardware

| Feature | State | Notes |
|---|---|---|
| Display, touch, brightness | works | Brightness uses our AIDL lights HAL (`vendor/hals/lights`). |
| Wi-Fi | works | prima/pronto, built in. |
| Bluetooth | works | |
| GPS | works | |
| Sensors | works | |
| Rear camera (ov13855) | works | Autofocus works; no PDAF or OTP calibration. |
| Front camera (s5k4h7) | works | |
| Depth camera (gc2375) | works | Exposed as camera id 2; not every camera app shows aux cameras. |
| Flash / torch | works | Rear LED only for torch. |
| Fingerprint | works | Unlock, plus swipe down/up to open/close notifications. |
| Speaker audio | works | TFA9874 amplifier. |
| Earpiece, headset, mic in calls | untested | |
| Video HW encode/decode | works | Uses river OMX libraries. |
| Charging | works | PC (500 mA) and wall charger. |
| USB | works | adb, MTP, and the USB preferences screen. PTP untested. |
| Calls / SMS / mobile data | **untested** | Nobody has tried with a SIM yet. |
| NFC, OTG | untested | |

## Known issues

- **SELinux is permissive.** It is set on the kernel command line (`boot/mkboot.sh`). The aosp_deen
  vendor policy (VNDK 32) was never written for Android 17's platform policy.
- **Data encryption is disabled.** `vendor/patches/etc_fstab.qcom.diff` removes `encryptable=`
  from userdata. It was turned off during bring-up, and re-enabling it (FBE with the QTI keymaster
  on this kernel) hasn't been tried.
  **Anyone with the phone and a PC can read your data.**
- **Occasional freeze on first boot.** About 1 in 11 boots that compile apps (odrefresh/dex2oat)
  freezes with no kernel message. A normal boot froze once, around 2 minutes in. Hold power about
  10 s to restart; the next boot usually completes. The watchdog is off, so it does not reset
  by itself. Hung-task and lockup detectors are enabled so a freeze may leave evidence in
  `/sys/fs/pstore` after the restart.
- **UI is slower than on Android 10.** SystemUI frames are CPU-bound on the Cortex-A53 cores, not
  a driver bug. Setting animation scale to 0.5x helps.
- **Don't test kernels with `fastboot boot`.** On deen, QTI keymaster refuses to start on any
  fastboot-booted image, so vold waits forever. Flash to `boot_b` and keep a known-good image to
  restore from TWRP.
- **GSI updates need re-checking.** Android 17 mainline modules assume a 5.x kernel (BPF ringbuf,
  LPM tries, newer BPF hooks). The 20261210 GSI handles that itself ("continuing degraded"), so
  some BPF networking features (e.g. LPM-trie based maps) are simply off. Other builds may need
  the patchers in `system/tools/` again.
- The kernel patch keeps two bring-up aids, both described in [kernel/README.md](../kernel/README.md):
  - `deen_initdebug=1`: off unless set on the command line;
  - an early-boot pstore marker in `head.S`: harmless.
