# Notice about proprietary files

This repository does **not** contain or redistribute firmware, libraries or configuration files
owned by Motorola, Lenovo, Qualcomm, Google or other third parties.

`vendor/tools/prepare.py` reads those files from images **you** download (listed in
docs/sources.md), and patches some of them on your machine.
- Patching happens only to make them interoperate with this kernel and Android version.
- The patches are byte replacements that the scripts describe and check.
- Results are verified by md5 against a working device.

The resulting payload, TWRP zip and system image contain those third-party files. They are for use
on your own device. **Do not publish them.**

Third-party code this project depends on keeps its own license:
- the Linux kernel (GPL-2.0);
- the LineageOS GSI (Apache-2.0 and others);
- AOSP `avbtool` (Apache-2.0), used as an external tool.

Motorola, Moto, Qualcomm, Snapdragon, Android and LineageOS are trademarks of their owners. This
project is not affiliated with or endorsed by any of them.
