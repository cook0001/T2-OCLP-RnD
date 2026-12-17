# T2 Mac Volunteer Capture Kit

These read-only tools collect hardware dumps, USB port maps, OpenCore debug logs (`opencore-*.txt`), kernel/Bridge/SEP reports, and macOS Unified Logs from Tahoe-dropped **Intel T2 Macs** without modifying your internal macOS drive.

Target models:
- **2017**: `iMacPro1,1`
- **2018**: `MacBookAir8,1`, `MacBookPro15,1`, `MacBookPro15,2`, `Macmini8,1`
- **2019**: `MacBookAir8,2`, `MacBookPro15,3`, `MacBookPro15,4`
- **2020**: `MacBookAir9,1`, `MacBookPro16,3`

Tahoe-supported Intel T2 Macs (`MacBookPro16,1`, `MacBookPro16,2`, `MacBookPro16,4`, `iMac20,1`, `iMac20,2`, `MacPro7,1`) are also welcome as native reference captures.

To check your exact identifier in Terminal:

```sh
sysctl -n hw.model
```

> [!WARNING]
> **Update Notice (`T2TahoeFixup 1.1.8` / `1.1.9`):** Always use an EFI built with **`T2TahoeFixup 1.2.0` or newer** before installing Safari or macOS Software Updates.
> - **`T2TahoeFixup 1.1.8`**: installing a Safari update (such as Safari 27.2) triggers a next-reboot `BORD: 13` / `ignite() returned 80` kernel panic when grafting the down-level Safari Cryptex (fixed in `1.1.9+`).
> - **`T2TahoeFixup 1.1.9` and earlier**: macOS OTA updates (e.g., `26.7.3` -> `26.7.4`) abort during `VERIFY_START` with `MSU_ERR_CONTENT_HASHES (21)` (`SHA-256 mismatch for .../source/boot/BuildManifest.plist`) (fixed in `1.2.0+`).

> [!TIP]
> **Recovering from `AppleKeyStore: sks timeout strike` after an unclean shutdown:** If a forced power-off, freeze, panic, or empty battery leaves the T2 Secure Enclave wedged on the next boot, simply boot **native macOS Recovery** (`Command + R`, without OpenCore) and choose **Apple menu -> Restart** — no `nvram -c` or NVRAM reset (`Option + Command + P + R`) is needed, keeping your Wi-Fi, audio, and boot preferences intact ([BridgePatcher #1096](https://github.com/bridgepatcher/BridgePatcher/issues/1096)). OpenCore's own **Reset NVRAM** and **Shut Down** entries do not clear this wedged state.

## Direct Downloads

- **Diagnostics App & Recovery Collector (`Mode 1` / `Mode 3`)**: [PatchCraft Diagnostics Releases](https://github.com/cook0001/PatchCraft-Diagnostics/releases/latest) (`PatchCraft-Diagnostics-*.dmg` / `.zip` + standalone `Collect-PatchCraft-Diagnostics.command`)
- **Mode 2 Debug USB EFIs & Tahoe Test EFI**: [T2-OCLP-RnD Releases](https://github.com/cook0001/T2-OCLP-RnD/releases) (OpenCore `1.0.9`, `T2TahoeFixup 1.2.0`, and `T2WLANInjector` / `T2WLANHashstore 1.2.0`)

| Model / Kit | Purpose | Direct Download |
|---|---|---|
| All T2 Macs (`Mode 1` / `Mode 3`) | Signed macOS diagnostics app & Recovery collector | [PatchCraft Diagnostics (latest)](https://github.com/cook0001/PatchCraft-Diagnostics/releases/latest) |
| Standalone script | Direct `curl` / Terminal / RecoveryOS run | [Collect-PatchCraft-Diagnostics.command](https://github.com/cook0001/PatchCraft-Diagnostics/releases/latest/download/Collect-PatchCraft-Diagnostics.command) |
| `iMacPro1,1` (`Mode 2`) | External USB Debug EFI (`OpenCore 1.0.9` + `T2TahoeFixup 1.2.0`) | [iMacPro1.1-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/latest/download/iMacPro1.1-Diag-EFI.zip) |
| `MacBookAir8,1` (`Mode 2`) | External USB Debug EFI (`OpenCore 1.0.9` + `T2TahoeFixup 1.2.0` + SSV-safe `BCM4355` Wi-Fi kexts) | [MacBookAir8.1-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/latest/download/MacBookAir8.1-Diag-EFI.zip) |
| `MacBookAir8,2` (`Mode 2`) | External USB Debug EFI (`OpenCore 1.0.9` + `T2TahoeFixup 1.2.0` + SSV-safe `BCM4355` Wi-Fi kexts) | [MacBookAir8.2-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/latest/download/MacBookAir8.2-Diag-EFI.zip) |
| `MacBookAir9,1` (`Mode 2`) | External USB Debug EFI (`OpenCore 1.0.9` + `T2TahoeFixup 1.2.0` + SSV-safe `BCM4377b` Wi-Fi kexts) | [MacBookAir9.1-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/latest/download/MacBookAir9.1-Diag-EFI.zip) |
| `MacBookPro15,1` (`Mode 2`) | External USB Debug EFI (`OpenCore 1.0.9` + `T2TahoeFixup 1.2.0`) | [MacBookPro15.1-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/latest/download/MacBookPro15.1-Diag-EFI.zip) |
| `MacBookPro15,2` (`Mode 2`) | External USB Debug EFI (`OpenCore 1.0.9` + `T2TahoeFixup 1.2.0`) | [MacBookPro15.2-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/latest/download/MacBookPro15.2-Diag-EFI.zip) |
| `MacBookPro15,3` (`Mode 2`) | External USB Debug EFI (`OpenCore 1.0.9` + `T2TahoeFixup 1.2.0`) | [MacBookPro15.3-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/latest/download/MacBookPro15.3-Diag-EFI.zip) |
| `MacBookPro15,4` (`Mode 2`) | External USB Debug EFI (`OpenCore 1.0.9` + `T2TahoeFixup 1.2.0` + SSV-safe `BCM4377b` Wi-Fi kexts) | [MacBookPro15.4-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/latest/download/MacBookPro15.4-Diag-EFI.zip) |
| `MacBookPro16,3` (`Mode 2`) | External USB Debug EFI (`OpenCore 1.0.9` + `T2TahoeFixup 1.2.0` + SSV-safe `BCM4377b` Wi-Fi kexts) | [MacBookPro16.3-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/latest/download/MacBookPro16.3-Diag-EFI.zip) |
| `Macmini8,1` (`Mode 2`) | External USB Debug EFI (`OpenCore 1.0.9` + `T2TahoeFixup 1.2.0`) | [Macmini8.1-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/latest/download/Macmini8.1-Diag-EFI.zip) |
| All 10 dropped T2 Macs (`Tahoe Test`) | External USB EFI with `OpenCore 1.0.9` + `T2TahoeFixup 1.2.0` + `T2WLAN` kexts | [T2-Tahoe-Test-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/latest/download/T2-Tahoe-Test-EFI.zip) |

`PatchCraft Diagnostics.app` is a signed and Apple-notarized Universal2 macOS app (macOS 10.13+). Its standalone collector script (`Collect-PatchCraft-Diagnostics.command`) uses only built-in macOS `zsh` and system utilities (no Python, Homebrew, or Xcode Command Line Tools required) and can be exported onto a USB drive directly from the app via **Logs & Tools -> Export Collector Script for Recovery...**.

> **Administrator (`sudo`) Privileges:** Full T2 diagnostics require `sudo` / administrator privileges on normal macOS to capture `dmesg` (`t2_boot_signals.txt`), mount and inspect EFI and all APFS `Preboot` volumes read-only (`all_preboot.txt`), copy protected `/var/log` files, and read root-only `ProxiedDevice-Bridge` / `PanicReporter` logs. Approve the admin prompt in the app or run `sudo zsh ./Collect-PatchCraft-Diagnostics.command`. (In macOS Recovery Terminal, commands already run as `root`.)

## Mode 1: Native Hardware and USB Map Capture (Start Here)

Run this on your normal **Sonoma or Sequoia** install. No reboot, no SIP changes, and no USB installer required:

1. **Before running the collector**, briefly plug a USB drive, mouse, or USB-C adapter into **every physical USB-A, USB-C, and Thunderbolt port** on your Mac (test both a USB 2.0 device and a USB 3.0 device if available). On T2 Macs, unused Thunderbolt USB controllers power down and will not appear in IORegistry until awakened.
2. Open **PatchCraft Diagnostics.app** (from [PatchCraft Diagnostics Releases](https://github.com/cook0001/PatchCraft-Diagnostics/releases/latest)), or run the standalone collector in Terminal:

   ```sh
   curl -fsSLO https://github.com/cook0001/PatchCraft-Diagnostics/releases/latest/download/Collect-PatchCraft-Diagnostics.command
   curl -fsSLO https://github.com/cook0001/PatchCraft-Diagnostics/releases/latest/download/SHA256SUMS.txt
   grep Collect-PatchCraft-Diagnostics.command SHA256SUMS.txt | shasum -a 256 -c -
   sudo zsh ./Collect-PatchCraft-Diagnostics.command --redact-identifiers
   ```

3. Select your stage/notes (for example, `Mode 1 native Sequoia, all USB ports woken`), check **Redact hardware identifiers** before posting publicly, and approve the admin prompt for full EFI/Preboot/`dmesg` capture (skipping still captures basic unprivileged hardware/USB tables).
4. Upload all generated `patchcraft-diag-*.zip` files written to your Desktop (revealed in Finder when done). If the archive exceeds 24 MB, the collector automatically splits it into GitHub-uploadable `.zip` parts.

What Mode 1 gives us:
- Exact board IDs (`IODeviceTree`), Intel/AMD GPU PCI IDs, Broadcom Wi-Fi/BT, Ethernet, NVMe, and T2 coprocessor PCI info.
- Full `AppleUSBXHCIPCI` / `AppleUSBXHCI` / `AppleUSBHostController` / `IOUSBHostDevice` IORegistry XML dumps needed to build OCLP `USBMaps/<Model>.plist` for macOS Tahoe.
- Native T2/SEP service trees (`AppleSEPManager`, `AppleUSBiBridge`, `IOBufferCopyController`, `AppleKeyStore`, `BridgeAudioController`, `BridgeAudioCommunication`).

## Mode 2: Capture `opencore-*.txt` on a Spare External USB Drive

This captures where unmodified DEBUG OpenCore + verbose macOS Tahoe stops on a T2 Mac without touching your internal drive or NVRAM.

### One-Time T2 Security Preparation

By default, T2 Macs block booting `EFI Boot` from external USB drives:

1. Shut down, power on, and hold **`Command + R`** to enter **macOS Recovery**.
2. Choose **Utilities -> Startup Security Utility** and unlock with your admin password.
3. Temporarily select **No Security** and **Allow booting from external or removable media**.
4. You can restore **Full Security** / **Disallow booting from external media** at any time after testing.

### Boot and Capture Steps

1. Prepare a **spare USB flash drive or external USB SSD** formatted as **GPT / FAT32** (or use an external macOS Tahoe installer USB whose EFI partition you want to test with).
2. Extract `<Model>-Diag-EFI.zip` for your Mac and copy the `EFI` folder onto the **USB drive's `EFI` partition** (never onto your internal disk).
   - This config uses OpenCore DEBUG (`Target=0x43`, `DisplayLevel=0x80000042`), `LauncherOption=Disabled` and `NVRAM WriteFlash=False` (so your internal disk boot order and NVRAM stay untouched), `APFS HideVerbose=False` (so early `boot.efi` messages remain visible), verbose `-v`, `msgbuf=1048576` (1 MB kernel `dmesg` buffer so early `AppleKeyStore` / SEP lines stay intact), `-no_compat_check`, `-liludbgall liludump=90`, `DebugEnhancer.kext`, `SecureBootModel=Disabled`, `ProtocolOverrides -> DataHub=False` and `UpdateSMBIOS=False` (preserving `apple-coprocessor-version = 0x20000` for T2 SEP keybag unwrapping), `gpu-power-prefs` iGPU routing on `MacBookPro15,1`, and the `x86legacyap` `Booter -> Patch` for Tahoe APFS root-hash manifest lookups.
3. Reboot holding **`Option` (`Alt`)**, select **`EFI Boot`**, and attempt booting your **external Tahoe installer or external test volume**.
4. If macOS kernel panics or hangs after OpenCore hands off to the kernel, **take a clear photo of the screen** showing the panic backtrace (`AppleSEPManager`, `AppleKeyStore`, `IOBufferCopyController`, `AppleCredentialManager`, etc.).
5. **If internal APFS volumes fail to mount or Tahoe panics before userspace**, first export `Collect-PatchCraft-Diagnostics.command` onto the USB drive (via **Logs & Tools -> Export Collector Script for Recovery...** in PatchCraft Diagnostics or `curl` from [PatchCraft Diagnostics Releases](https://github.com/cook0001/PatchCraft-Diagnostics/releases/latest)), reboot into **macOS Recovery** through the same USB `EFI Boot` (`Option` -> `EFI Boot` -> Recovery), open **Utilities -> Terminal**, and run:

   ```sh
   zsh /Volumes/<USB>/Collect-PatchCraft-Diagnostics.command --terminal --redact-identifiers --out /Volumes/<USB>
   ```

   Running the collector from RecoveryOS captures early `dmesg` (`AppleKeyStore _sep_enabled`, `AppleCredentialManager eosDeviceType`), `IODeviceTree:/efi/platform` (`apple-coprocessor-version`), NVRAM `aapl,panic-info`, read-only scans of all APFS `Preboot` `.im4m` manifests (even when the encrypted Data volume cannot mount), `ProxiedDevice-Bridge` / `PanicReporter` logs, and the USB's `opencore-*.txt` + `config.plist` onto your USB drive in one pass.
6. Otherwise, reboot back into your normal internal macOS install with the test USB still plugged in, run **PatchCraft Diagnostics.app** (or `Collect-PatchCraft-Diagnostics.command`), approve the admin prompt, attach any panic screen photo, and upload all generated `patchcraft-diag-*.zip` files.

## Testing Open-Source `T2TahoeFixup 1.2.0` (`T2-Tahoe-Test-EFI.zip`)

`T2-Tahoe-Test-EFI.zip` is a standalone external-USB DEBUG OpenCore `1.0.9` profile (with `#673`/`#675` `CR0.WP` write-unprotect fixes) bundling the open-source BSD-3-Clause `T2TahoeFixup 1.2.0`, `T2WLANInjector 1.2.0`, and `T2WLANHashstore 1.2.0` kexts (`MinKernel=25.0.0`, `-t2dbg`, `msgbuf=1048576`) without `RestrictEvents.kext` or `WhateverGreen.kext`, paired with the `x86legacyap` `Booter -> Patch`, `DisableIoMapper=False` / `DisableIoMapperMapping=False`, and native DataHub/SMBIOS/AGDP preservation (`ProtocolOverrides -> DataHub=False`, `UpdateSMBIOS=False`, `Automatic=False`).

1. Format a spare USB drive as **GPT / FAT32** and copy the `EFI` folder from `T2-Tahoe-Test-EFI.zip` onto its `EFI` partition (and optionally export `Collect-PatchCraft-Diagnostics.command` onto the USB data volume for offline Recovery captures).
2. **Model-specific overrides** (included in `Model-Overrides/` inside the zip):
   - `MacBookAir8,1` / `MacBookAir8,2`: replace `EFI/OC/config.plist` with `Model-Overrides/MacBookAir8.x-config.plist` (enables SSV-safe `T2WLANInjector.kext` + `T2WLANHashstore.kext` for `BCM4355`; stage your local pre-Tahoe donor firmware into `/usr/local/share/firmware/wifi/C-4355__s-C1/` first using `OpenCore-Patcher --stage_t2_wifi`).
   - `MacBookAir9,1` / `MacBookPro15,4` / `MacBookPro16,3`: replace `EFI/OC/config.plist` with `Model-Overrides/BCM4377b-config.plist` (enables SSV-safe `T2WLANInjector.kext` + `T2WLANHashstore.kext` for `BCM4377b`; stage your local pre-Tahoe Sequoia donor firmware into `/usr/local/share/firmware/wifi/C-4377__s-B3/` first using `OpenCore-Patcher --stage_t2_wifi`).
   - `MacBookPro15,1`: replace `EFI/OC/config.plist` with `Model-Overrides/MacBookPro15.1-config.plist` (adds volatile iGPU `gpu-power-prefs`).
   - `iMacPro1,1`: replace `EFI/OC/config.plist` with `Model-Overrides/iMacPro1.1-config.plist` (enables `IOS3XeFamily.kext`).
   - All other dropped T2 models (`Macmini8,1`, `MacBookPro15,2`, `MacBookPro15,3`): use the default `EFI/OC/config.plist` directly.
3. Boot via **`Option` -> `EFI Boot`** into a **Tahoe installer, Tahoe Recovery, or external test Tahoe install**.
4. Capture diagnostics afterward (inside Tahoe via **PatchCraft Diagnostics.app**, or inside Tahoe Recovery booted through the same USB EFI via `zsh /Volumes/<USB>/Collect-PatchCraft-Diagnostics.command --terminal --redact-identifiers --out /Volumes/<USB>`) so `t2_boot_signals.txt`, `dmesg`, `IODeviceTree:/efi/platform`, and `Lilu_*.txt` confirm `T2TahoeFixup` activation and `AppleKeyStore` `_sep_enabled=1`.

## Mode 3: Working or Test `BridgePatcher` Reference Capture

If you have already booted or tested **BridgePatcher** (or another Tahoe T2 boot setup) on an external test volume:

1. Run **PatchCraft Diagnostics.app** (or `sudo zsh ./Collect-PatchCraft-Diagnostics.command --redact-identifiers`) with administrator privileges so the collector captures your EFI partition and all APFS `Preboot` volumes read-only along with `dmesg`, protected `/var/log`, and `ProxiedDevice-Bridge` / `PanicReporter` logs.
2. If capturing an unbootable external test volume from macOS Recovery or another macOS install, select it in the app's **Target Volume** picker or pass `--target-volume "/Volumes/<TestVolume>"` so target-volume `SystemVersion.plist`, `/Library/Extensions`, KDKs, panics, and logs are included too.
3. Upload the generated `patchcraft-diag-*.zip` file(s). It captures:
   - Sanitized `EFI/OC/config.plist` (`ACPI->Add`, `Kernel->Block/Patch/Add`, `NVRAM boot-args`, `SecureBootModel`) and kext version inventory
   - `opencore-*.txt` and `Lilu_*.txt` logs
   - Loaded kexts (`kmutil showloaded` / `kextstat`), `/Library/Extensions`, `csrutil status`, `authenticated-root status`, APFS snapshot layout, T2 ARV / `Preboot` `.im4m` manifest & `boot.efi` `SBGMFNS` status (`t2_arv_status.txt`), and `dmesg`
   - T2/SEP/Bridge IORegistry dumps, `/Library/Logs/DiagnosticReports` (`*.panic`, `*Bridge*`, `*SEP*`, `*.ips`), `/var/log`, and Unified Logs

## Privacy and Redaction

Before zipping, PatchCraft Diagnostics always removes or replaces:
- MAC addresses, Bluetooth controller info, Find My / iCloud NVRAM tokens (`fmm-mobileme-token-*`), Wi-Fi SSIDs/BSSIDs/passphrases, network signatures, computer and user names, email addresses, and local `/Users/<username>` paths (preserving `/Users/Shared`).

Hardware identifiers (`SystemSerialNumber`, `MLB`, `ROM`, `SystemUUID`, `BoardSerialNumber`, `IOPlatformSerialNumber`, `IOPlatformUUID`, spoofed serial NVRAM keys, and OpenCore `ApECID`) are kept by default for private T2 research. Enable **Redact hardware identifiers** in the app (or pass `--redact-identifiers` on the CLI) before posting to a public GitHub issue.

You can unzip and inspect every file before uploading. See [cook0001/PatchCraft-Diagnostics](https://github.com/cook0001/PatchCraft-Diagnostics) for all CLI flags and RecoveryOS instructions.

## Where to Post Your Bundle

Post your `patchcraft-diag-*.zip` file(s) (along with the paste-ready snippet from `SUMMARY.md`) on this repository's **Issues** tab:
- **Repository Issues**: https://github.com/cook0001/T2-OCLP-RnD/issues
  - Reply to the pinned **`[T2 OCLP R&D] Post Your T2 Mac Diagnostic Bundles Here`** thread, or open **New Issue -> T2 Mac Volunteer Data**.
  - Include your `hw.model`, capture mode (`Mode 1` / `Mode 2` / `Mode 3`), and macOS version(s) tested.
  - Attach all generated `.zip` parts if the collector split the bundle to stay under GitHub's 25 MB limit.

## Maintainer Quick Reference

Inspect any volunteer bundle (single `.zip`, split `.zip` parts, or extracted directory) and generate a draft `USBMaps/<Model>.plist` using `tools/triage_bundle.py` from [cook0001/PatchCraft-Diagnostics](https://github.com/cook0001/PatchCraft-Diagnostics):

```sh
# Print triage summary (including PCI/T2 devices, USB ports, EFI Kernel->Block/Patch/Add, panics) and export draft USB map
python3 tools/triage_bundle.py ~/Downloads/patchcraft-diag-*.zip --usb-out draft_usb.plist

# Machine-readable JSON summary
python3 tools/triage_bundle.py ~/Downloads/patchcraft-diag-*.zip --json

# Search across all logs without extracting
python3 tools/triage_bundle.py ~/Downloads/patchcraft-diag-*.zip --grep "AppleSEP|IOBufferCopy|Bridge" -i

# Audit redaction before archiving
python3 tools/triage_bundle.py ~/Downloads/patchcraft-diag-*.zip --check-redaction
```
