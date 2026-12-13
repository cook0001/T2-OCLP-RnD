# OpenCore Legacy Patcher (`T2-OCLP-RnD`) Licenses

This product includes software developed by Dortania and OpenCore Legacy Patcher contributors. It is an independent R&D fork maintained by Daniel Cook (`cook0001`) and is not affiliated with, endorsed by, or supported by Dortania, Dhinak G, Mykola Grymalyuk, Acidanthera, or Apple Inc.

Repository source files authored for OpenCore Legacy Patcher and this fork are distributed under the [BSD 4-Clause License](../LICENSE.txt) (upstream Copyright (c) 2020-2025 Dhinak G, Mykola Grymalyuk, and individual contributors; fork modifications Copyright (c) 2026 Daniel Cook).

Full verbatim third-party license texts and copyright notices for all bundled components are included in [THIRD-PARTY-NOTICES.txt](../THIRD-PARTY-NOTICES.txt) and packaged inside every distributed `.app`, `.pkg`, standalone `ocpbp` archive, and T2 volunteer EFI `.zip` bundle.

## Bundled Components by License

### BSD 3-Clause

* [OpenCorePkg 1.0.9](https://github.com/acidanthera/OpenCorePkg/blob/master/LICENSE.txt) (`OpenCore.efi`, `OpenRuntime.efi`, `OpenCanopy.efi`, `OpenLinuxBoot.efi`, `ResetNvramEntry.efi`, `ocvalidate`, `macserial`, `disklabel`, `RsaTool`, `create_vault.sh`, `sign.command`)
* [T2TahoeFixup 1.1.9](https://github.com/cook0001/T2TahoeFixup/blob/main/LICENSE) (Daniel Cook, Matteo Iaccarino, Yan Zhaltkevich, and T2TahoeFixup contributors)
* [T2WLANInjector 1.1.9 & T2WLANHashstore 1.1.9](https://github.com/cook0001/T2TahoeFixup/blob/main/wifi/LICENSE) (Daniel Cook)
* [Lilu 1.7.2](https://github.com/acidanthera/Lilu/blob/master/LICENSE.txt)
* [WhateverGreen 1.7.1 & 1.6.9-Navi](https://github.com/acidanthera/WhateverGreen/blob/master/LICENSE.txt)
* [AirportBrcmFixup 2.2.1](https://github.com/acidanthera/AirportBrcmFixup/blob/master/LICENSE.txt)
* [AppleALC 1.6.3 & 1.6.3-Jazzzny](https://github.com/acidanthera/AppleALC/blob/master/LICENSE.txt)
* [CPUFriend 1.3.0](https://github.com/acidanthera/CPUFriend/blob/master/LICENSE)
* [CryptexFixup 1.0.5](https://github.com/acidanthera/CryptexFixup/blob/master/LICENSE.txt)
* [DebugEnhancer 1.1.1](https://github.com/acidanthera/DebugEnhancer/blob/master/LICENSE.txt)
* [FeatureUnlock 1.1.8](https://github.com/acidanthera/FeatureUnlock/blob/master/LICENSE.txt)
* [RestrictEvents 1.1.7](https://github.com/acidanthera/RestrictEvents/blob/master/LICENSE.txt) and `EFICheckDisabler` (derived from `RestrictEvents`)
* [RSRHelper 1.0.2](https://github.com/khronokernel/RSRHelper/blob/main/LICENSE.txt)
* [Innie 1.3.1](https://github.com/cdf/Innie/blob/master/LICENSE.txt)
* [py_sip_xnu](https://github.com/khronokernel/py_sip_xnu), [macOS-Pkg-Builder](https://github.com/ripeda/macOS-Pkg-Builder), [mac-signing-buddy](https://github.com/ripeda/mac-signing-buddy), [idna](https://github.com/kjd/idna)

### BSD 2-Clause and BSD-2-Clause-Patent

* [SimpleMSR 1.0.0](https://github.com/arter97/SimpleMSR/blob/master/LICENSE) (BSD 2-Clause, Juhyung Park)
* [EDK II / OcBinaryData UEFI Drivers](https://github.com/tianocore/edk2/blob/master/License.txt) (`ExFatDxeLegacy.efi`, `NvmExpressDxe.efi`, `UsbBusDxe.efi`, `XhciDxe.efi`, BSD-2-Clause-Patent)
* [packaging](https://github.com/pypa/packaging) (dual Apache-2.0 OR BSD-2-Clause)

### BSD 3-Clause + GNU GPL v2.0

* [NVMeFix 1.1.3-PMFix](https://github.com/acidanthera/NVMeFix/blob/master/LICENSE.txt) (BSD 3-Clause for Acidanthera NVMeFix code + GNU GPL v2.0 for Linux kernel NVMe quirk tables; includes `initActivePM()` allocation size fix by Daniel Cook)

### GNU GPL v2.0

* [BlueToolFixup 2.7.2 (`BrcmPatchRAM`)](https://github.com/acidanthera/BrcmPatchRAM/blob/master/LICENSE) (GNU GPL v2.0)
* [PyInstaller](https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt) (GNU GPL v2.0-or-later with Bootloader Exception)

### GNU GPL v3.0-or-later

* [GNU Binutils 2.41 `strings`](https://ftp.gnu.org/gnu/binutils/binutils-2.41.tar.xz) (`payloads/Tools/CreateVault/strings`, GNU GPL v3.0-or-later)

### Apache License 2.0

* [OpenSSL 3.1.3](https://github.com/openssl/openssl/blob/master/LICENSE.txt) (`payloads/Tools/CreateVault/openssl`)
* [requests](https://github.com/psf/requests/blob/main/LICENSE)

### wxWindows Library Licence 3.1 (LGPL v2.0-or-later with wxWindows Exception)

* [wxPython 4.2.2 / wxWidgets](https://github.com/wxWidgets/wxWidgets/blob/master/docs/licence.txt)

### MPL 2.0, MIT, and Public Domain

* [certifi](https://github.com/certifi/python-certifi/blob/master/LICENSE) (MPL 2.0)
* [pyobjc](https://github.com/ronaldoussoren/pyobjc), [markdown2](https://github.com/trentm/python-markdown2), [urllib3](https://github.com/urllib3/urllib3), [charset-normalizer](https://github.com/jawah/charset_normalizer) (MIT)
* [py-applescript](https://github.com/rdhyee/py-applescript) (Public Domain)

### All Rights Reserved to Respective Authors

* `AMFIPass 1.4.1` - Dhinak G
* `AutoPkgInstaller 1.0.4` - Khronokernel / Dortania
* `CSLVFixup 2.6.1` - Dhinak G / Acidanthera
* `RSRRepair` - Khronokernel / flagersgit
* `purgePendingUpdate`, `diags.efi`, `ASPP-Override`, `BacklightInjector`, `Bluetooth-Spoof`, `ECM-Override`, `SMC-Spoof` - Dortania
* `AMDGOP.efi`, `NVGOP_GK.efi` - respective GPU GOP / Dortania authors
* [FixPCIeLinkRate.efi](https://github.com/joevt/joevtApps) - joevt
* [AMDGPUWakeHandler 1.0.0](https://github.com/blackgate/AMDGPUWakeHandler) - Hugo Pires (blackgate)
* [KDKlessWorkaround 1.0.0](https://github.com/flagersgit/KDKlessWorkaround) - flagers
* `LegacyKeyboardInjector 1.0.0` - Jazzzny
* [AAAMouSSE](https://forums.macrumors.com/threads/mp3-1-others-sse-4-2-emulation-to-enable-amd-metal-driver.2206682/), [telemetrap](https://forums.macrumors.com/threads/mp3-1-others-sse-4-2-emulation-to-enable-amd-metal-driver.2206682/post-28447707), and [SurPlus](https://github.com/reenigneorcim/SurPlus) - Syncretic
* [VMM Patch Set](https://github.com/dortania/OpenCore-Legacy-Patcher/blob/4a8f61a01da72b38a4b2250386cc4b497a31a839/payloads/Config/config.plist#L1222-L1281) and `LegacyUSBVideoSupport` - parrotgeek1
* Apple Binaries (`apfs_aligned.efi`, `IOS3XeFamily.kext`, and legacy macOS kexts in `payloads.dmg`; `Universal-Binaries.dmg` / `PatcherSupportPkg` is not bundled in the T2-only `.app` because Apple T2 Macs keep SSV sealed on macOS Tahoe) - Apple Inc. and respective authors
