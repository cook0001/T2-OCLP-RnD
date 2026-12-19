# OpenCore Legacy Patcher T2

OpenCore Legacy Patcher T2 is a dedicated fork of [dortania/OpenCore-Legacy-Patcher](https://github.com/dortania/OpenCore-Legacy-Patcher) focused exclusively on running **macOS 26 Tahoe** on the **10 Tahoe-dropped Intel Macs with the Apple T2 Security Chip** while keeping System Integrity Protection (SIP) enabled and the APFS Signed System Volume (SSV) sealed, with zero root volume patching.

> [!IMPORTANT]
> **Supported Hardware Only:** This release targets the 10 Tahoe-dropped Apple T2 Intel Macs (`iMacPro1,1`, `MacBookAir8,1`, `MacBookAir8,2`, `MacBookAir9,1`, `MacBookPro15,1`, `MacBookPro15,2`, `MacBookPro15,3`, `MacBookPro15,4`, `MacBookPro16,3`, `Macmini8,1`). Native Tahoe T2 Macs (2019-2020) and non-T2 Macs are not build targets. For non-T2 Intel Macs, use [cook0001/OpenCore-Legacy-Patcher](https://github.com/cook0001/OpenCore-Legacy-Patcher) or upstream [dortania/OpenCore-Legacy-Patcher](https://github.com/dortania/OpenCore-Legacy-Patcher).
>
> This project is maintained independently by Daniel Cook (`@cook0001`, PatchCraft) and is not affiliated with, endorsed by, sponsored by, or supported by Dortania, Dhinak G, Mykola Grymalyuk, Acidanthera, or Apple Inc. Please open issues on [this repository](https://github.com/cook0001/T2-OCLP-RnD/issues) rather than contacting Dortania.

* Documentation & downloads: [t2oclp.patchcraft.dev](https://t2oclp.patchcraft.dev/)
* Supported models and verification status: [docs/MODELS.md](./docs/MODELS.md)
* Diagnostics collector: [PatchCraft Diagnostics](https://github.com/cook0001/PatchCraft-Diagnostics/releases/latest) (`PatchCraft Diagnostics.app` + standalone `Collect-PatchCraft-Diagnostics.command`)
* Issues and troubleshooting: [GitHub Issues](https://github.com/cook0001/T2-OCLP-RnD/issues)
* Building from source: [SOURCE.md](./SOURCE.md)
* Privacy and licenses: [PRIVACY.md](./PRIVACY.md), [LICENSE.txt](./LICENSE.txt), [docs/LICENSE.md](./docs/LICENSE.md), [THIRD-PARTY-NOTICES.txt](./THIRD-PARTY-NOTICES.txt)

> [!WARNING]
> **Update Notice (`T2TahoeFixup 1.1.8` / `1.1.9`):** Always use a release bundling **`T2TahoeFixup 1.2.0` or newer** and rebuild/reinstall OpenCore before installing Safari or macOS Software Updates.
> - `T2TahoeFixup 1.1.8`: installing a Safari update (such as Safari 27.2) triggers a next-reboot `BORD: 13` / `ignite() returned 80` kernel panic when grafting the down-level Safari Cryptex (fixed in `1.1.9+`).
> - `T2TahoeFixup 1.1.9` and earlier: macOS OTA updates (such as `26.7.3` -> `26.7.4`) abort during `VERIFY_START` with `MSU_ERR_CONTENT_HASHES (21)` because the hash-verified OTA source manifest was patched in place (fixed in `1.2.0+`).

## Architecture and Capabilities

* **OpenCore `1.0.9`** with Acidanthera `CR0.WP` write-unprotect fixes (`#673` / `#675`) for `iMacPro1,1` and strict T2 UEFI firmwares, plus `apfs_aligned.efi` for macOS 26 FileVault 2 boot support and `diags.efi` for `iMacPro1,1` 5K Dual DisplayPort chainloading
* **`T2TahoeFixup 1.2.0`** ([cook0001/T2TahoeFixup](https://github.com/cook0001/T2TahoeFixup), BSD 3-Clause, `MinKernel = 25.0.0`) paired with the `x86legacyap` ARV root-hash `Booter -> Patch`, without `RestrictEvents.kext`
* **No root patching**: SIP stays enabled (`0x0`), AMFI remains active, and the APFS Signed System Volume stays sealed, keeping FileVault 2, Touch ID, Apple Pay, hardware SEP, and native macOS OTA Software Updates intact
* **Hardware T2 invariants**: `SecureBootModel = Disabled`, `DmgLoading = Any`, `ApECID = 0`, `DisableIoMapper = False`, `DisableIoMapperMapping = False`, `HibernateMode = None`, `ForceBooterSignature = False`, stale hibernation NVRAM cleanup, clean-room 32-byte `15.16.0.0` `BridgeVersion.bin` staged next to OpenCore's EFI loaders for cold-boot / forced power-off / SMC-reset SEP keystore (`SKS`) reliability, native SMBIOS and DataHub pass-through (`UEFI -> ProtocolOverrides -> DataHub = False`), native Intel/AMD graphics and `AppleGraphicsDevicePolicy`, and clean boot-args (`keepsyms=1 -lilubetaall -no_compat_check`)
* **SSV-safe T2 Wi-Fi (`BCM4355` and `BCM4377b`)**: bundles `T2WLANInjector 1.2.0` + `T2WLANHashstore 1.2.0` (`MinKernel = 25.0.0`) and verifies/stages user-owned local pre-Tahoe donor firmware into `/usr/local/share/firmware/wifi/` without modifying `/System`:
  * `MacBookAir8,1` and `MacBookAir8,2` (`BCM4355`, `C-4355__s-C1`): macOS 12 Monterey and macOS 14 Sonoma verified SHA-256 donor manifests
  * `MacBookAir9,1`, `MacBookPro15,4`, and `MacBookPro16,3` (`BCM4377b`, `C-4377__s-B3`): macOS 15.7.7 (`24G720`) verified SHA-256 donor manifest
  * `iMacPro1,1`, `MacBookPro15,1`, `MacBookPro15,2`, `MacBookPro15,3`, and `Macmini8,1`: native `BCM4364` Wi-Fi supported out of the box in macOS Tahoe
* **T2 Pre-Flight & Wi-Fi panel and CLI gate**: read-only checks for `AppleSecureBootPolicy == 0x00`, `apple-coprocessor-version == 0x20000`, `bridgeOS` train, `AppleVTD`, SIP, APFS SSV seal status, `BOSUpdateStarted`, `AppleFailedBootPolicy`, and Wi-Fi firmware staging status (`--t2_preflight` and `--stage_t2_wifi`)

## System Requirements

| Requirement | Details |
| :--- | :--- |
| Host OS (running the app) | macOS 10.13 High Sierra or newer recommended (Apple `createinstallmedia` for Tahoe requires High Sierra+) |
| Host CPU architecture | Universal2 (`x86_64` + `arm64`); any Intel or Apple Silicon Mac can run the app to build external EFIs and USB installers by choosing a T2 Target Model in Settings or passing `--model <T2Model>` |
| Target hardware | One of the 10 Tahoe-dropped Apple T2 Intel Macs listed in [docs/MODELS.md](./docs/MODELS.md) |
| Target T2 preparation | Update to the latest native macOS release (`bridgeOS` `23P` or newer), and set Startup Security Utility in Recovery (`Command+R`) to **No Security** and **Allow booting from external or removable media** |
| Host free disk space | ~35 GB free to download and extract macOS Tahoe `InstallAssistant.pkg` |
| USB flash drive | 32 GB or larger |
| Runtime dependencies | Pre-built `.pkg` / `.app` releases require no Python or Xcode Command Line Tools; source runs require Python 3.11 from [python.org](https://www.python.org/downloads/macos/) |

## Running from Source and Building

See [SOURCE.md](./SOURCE.md) for Python setup and CLI usage.

```bash
# Launch GUI
python3 OpenCore-Patcher-GUI.command

# Run read-only T2 pre-flight checks on a dropped T2 Mac
python3 OpenCore-Patcher-GUI.command --t2_preflight

# Stage verified local pre-Tahoe Wi-Fi firmware (SSV-safe)
python3 OpenCore-Patcher-GUI.command --stage_t2_wifi

# Build an OpenCore EFI from CLI (local or external target)
python3 OpenCore-Patcher-GUI.command --build --model MacBookAir8,2

# Build OpenCore-Patcher.app, OpenCore-Patcher.pkg, and OpenCore-Patcher-Uninstaller.pkg
python3 Build-Project.command
```

## Verifying Releases and Build Provenance

Official releases from this repository are Universal2, Apple Developer ID signed and notarized, accompanied by `SHA256SUMS.txt`, and attested with GitHub SLSA build provenance:

```bash
# 1. Verify SHA-256 checksums
shasum -a 256 -c --ignore-missing SHA256SUMS.txt

# 2. Verify installer (.pkg) Developer ID signature, Gatekeeper assessment, and notarization ticket
pkgutil --check-signature OpenCore-Patcher.pkg
spctl --assess --type install -vv OpenCore-Patcher.pkg
xcrun stapler validate OpenCore-Patcher.pkg

# 3. Verify standalone app (.app) signature, Gatekeeper assessment, and notarization ticket
codesign --verify --deep --strict --verbose=2 OpenCore-Patcher.app
spctl --assess --type execute -vv OpenCore-Patcher.app
xcrun stapler validate OpenCore-Patcher.app

# 4. Verify GitHub SLSA build provenance attestation
gh attestation verify OpenCore-Patcher.pkg --repo cook0001/T2-OCLP-RnD
```

## Support

Open bug reports and troubleshooting threads on [GitHub Issues](https://github.com/cook0001/T2-OCLP-RnD/issues). Community discussion is also available on the [OpenCore Patcher Paradise Discord](https://discord.gg/rqdPgH8xSN).

Optional support for PatchCraft development and build infrastructure is welcome via [GitHub Sponsors](https://github.com/sponsors/cook0001) or [Ko-fi](https://ko-fi.com/patchcraft).

## Licenses and Third-Party Notices

This repository is licensed under the [BSD 4-Clause License](./LICENSE.txt) (upstream Copyright (c) 2020-2025 Dhinak G, Mykola Grymalyuk, and individual contributors; fork modifications Copyright (c) 2026 Daniel Cook).

*This product includes software developed by Dortania and OpenCore Legacy Patcher contributors.*

Bundled third-party components (`OpenCorePkg 1.0.9`, `Lilu 1.7.2`, `DebugEnhancer 1.1.1`, `T2TahoeFixup 1.2.0`, `T2WLANInjector 1.2.0`, `T2WLANHashstore 1.2.0`, `OpenSSL 3.1.3`, `GNU Binutils 2.41 strings`, `wxPython 4.2.2`, and Python dependencies) remain under their respective licenses. Complete verbatim notices are in [THIRD-PARTY-NOTICES.txt](./THIRD-PARTY-NOTICES.txt), summarized in [docs/LICENSE.md](./docs/LICENSE.md), and packaged inside every distributed `.app` and `.pkg`.

## Credits

### Fork Maintainer and T2 Contributors

* [Daniel Cook (cook0001)](https://github.com/cook0001)
  * Maintainer of OpenCore Legacy Patcher T2 ([t2oclp.patchcraft.dev](https://t2oclp.patchcraft.dev/)), [cook0001/OpenCore-Legacy-Patcher](https://github.com/cook0001/OpenCore-Legacy-Patcher), and [cook0001/T2TahoeFixup](https://github.com/cook0001/T2TahoeFixup)
  * T2 Tahoe OpenCore 1.0.9 integration, ARV `x86legacyap` Booter patch, native DataHub/AGDP/IOMMU preservation, SSV-safe `T2WLAN` Wi-Fi firmware staging, read-only T2 pre-flight gate, single-window wxPython GUI rework, and Universal2 Developer ID signing/notarization
* Matteo Iaccarino
  * Original author of `T2TahoeFixup` (BSD 3-Clause)
* [Yan Zhaltkevich](https://github.com/yan-zhaltkevich)
  * `T2TahoeFixup` manifest parser, security hardening, and host unit test contributions
* [borderxngel](https://github.com/borderxngel)
  * Real-hardware UEFI diagnostic captures and testing on `MacBookPro15,1` (T2) for macOS 26 Tahoe cold-boot, forced power-off, and SMC-reset `BridgeVersion.bin` fixes
* [Richard-Hanus](https://github.com/Richard-Hanus)
  * Real-hardware UEFI diagnostic captures and testing on `MacBookPro15,1` (T2) for macOS 26 Tahoe cold-boot SEP keystore (`SKS`) investigation

### Upstream OpenCore Legacy Patcher Contributors

* [Acidanthera](https://github.com/Acidanthera) — OpenCorePkg, Lilu, DebugEnhancer, and core EFI/kernel tooling
* [DhinakG](https://github.com/DhinakG) — Main upstream co-author
* [Khronokernel](https://github.com/Khronokernel) — Main upstream co-author
* [Ausdauersportler](https://github.com/Ausdauersportler), [vit9696](https://github.com/vit9696), [EduCovas](https://github.com/covasedu), [ASentientHedgehog](https://github.com/moosethegoose2213), [ASentientBot](https://github.com/ASentientBot), [cdf](https://github.com/cdf), [Syncretic](https://forums.macrumors.com/members/syncretic.1173816/), [dosdude1](https://github.com/dosdude1), [parrotgeek1](https://github.com/parrotgeek1), [BarryKN](https://github.com/BarryKN), [mario_bros_tech](https://github.com/mariobrostech), [arter97](https://github.com/arter97/), [Mr.Macintosh](https://mrmacintosh.com), [flagers](https://github.com/flagersgit), [joevt](https://github.com/joevt), [Jazzzny](https://github.com/Jazzzny), [crystall1nedev](https://github.com/crystall1nedev), and the MacRumors and Unsupported Mac communities
