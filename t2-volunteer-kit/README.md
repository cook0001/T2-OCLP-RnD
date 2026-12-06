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

## Direct Downloads

Release page: https://github.com/cook0001/T2-OCLP-RnD/releases/tag/t2-volunteer-kit-v1

| Model / Kit | Purpose | Direct Download |
|---|---|---|
| All T2 Macs (`Mode 1` / `Mode 3`) | Read-only collector + guide | [T2-Native-Capture-Kit.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/T2-Native-Capture-Kit.zip) |
| Standalone script | Direct `curl` / Terminal run | [Collect-OCLP-Diagnostics.command](https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/Collect-OCLP-Diagnostics.command) |
| `iMacPro1,1` (`Mode 2`) | External USB Debug EFI + collector | [iMacPro1.1-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/iMacPro1.1-Diag-EFI.zip) |
| `MacBookAir8,1` (`Mode 2`) | External USB Debug EFI + collector | [MacBookAir8.1-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/MacBookAir8.1-Diag-EFI.zip) |
| `MacBookAir8,2` (`Mode 2`) | External USB Debug EFI + collector | [MacBookAir8.2-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/MacBookAir8.2-Diag-EFI.zip) |
| `MacBookAir9,1` (`Mode 2`) | External USB Debug EFI + collector | [MacBookAir9.1-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/MacBookAir9.1-Diag-EFI.zip) |
| `MacBookPro15,1` (`Mode 2`) | External USB Debug EFI + collector | [MacBookPro15.1-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/MacBookPro15.1-Diag-EFI.zip) |
| `MacBookPro15,2` (`Mode 2`) | External USB Debug EFI + collector | [MacBookPro15.2-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/MacBookPro15.2-Diag-EFI.zip) |
| `MacBookPro15,3` (`Mode 2`) | External USB Debug EFI + collector | [MacBookPro15.3-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/MacBookPro15.3-Diag-EFI.zip) |
| `MacBookPro15,4` (`Mode 2`) | External USB Debug EFI + collector | [MacBookPro15.4-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/MacBookPro15.4-Diag-EFI.zip) |
| `MacBookPro16,3` (`Mode 2`) | External USB Debug EFI + collector | [MacBookPro16.3-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/MacBookPro16.3-Diag-EFI.zip) |
| `Macmini8,1` (`Mode 2`) | External USB Debug EFI + collector | [Macmini8.1-Diag-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/Macmini8.1-Diag-EFI.zip) |
| All 10 dropped T2 Macs (`Tahoe Test`) | External USB EFI with open-source `T2TahoeFixup 1.1.0` | [T2-Tahoe-Test-EFI.zip](https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/T2-Tahoe-Test-EFI.zip) |

`Collect-OCLP-Diagnostics.command` uses only built-in macOS `zsh` and system utilities (no Python, Homebrew, or Xcode Command Line Tools required). If Finder blocks double-clicking the unsigned `.command` file, right-click -> Open, or run `zsh ./Collect-OCLP-Diagnostics.command` in Terminal.

> **Administrator (`sudo`) Privileges:** Full T2 diagnostics require `sudo` / administrator privileges on normal macOS to capture `dmesg` (`t2_boot_signals.txt`), mount and inspect EFI and all APFS `Preboot` volumes read-only (`all_preboot.txt`), copy protected `/var/log` files, and read root-only `ProxiedDevice-Bridge` / `PanicReporter` logs. Approve the admin prompt when asked, pass `--sudo`, or run `sudo zsh ./Collect-OCLP-Diagnostics.command`. (In macOS Recovery Terminal, commands already run as `root`.)

## Mode 1: Native Hardware and USB Map Capture (Start Here)

Run this on your normal **Sonoma or Sequoia** install. No reboot, no SIP changes, and no USB installer required:

1. **Before running the script**, briefly plug a USB drive, mouse, or USB-C adapter into **every physical USB-A, USB-C, and Thunderbolt port** on your Mac (test both a USB 2.0 device and a USB 3.0 device if available). On T2 Macs, unused Thunderbolt USB controllers power down and will not appear in IORegistry until awakened.
2. Unzip `T2-Native-Capture-Kit.zip` and double-click `Collect-OCLP-Diagnostics.command`, or run in Terminal:

   ```sh
   curl -fsSLO https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/Collect-OCLP-Diagnostics.command
   sudo zsh ./Collect-OCLP-Diagnostics.command
   ```

3. Follow the brief prompts:
   - Enter your capture mode and any hardware notes (for example, `Mode 1 native Sequoia, all USB ports woken`).
   - Full capture requires `sudo` / administrator privileges (for `dmesg` boot signals, read-only EFI/Preboot inspection, protected `/var/log`, and `ProxiedDevice-Bridge` / `PanicReporter` logs). Skipping the admin prompt still captures basic unprivileged hardware/USB tables for Mode 1.
   - Skip screenshots or capture/attach anything relevant.
4. Upload all generated `oclp-diag-*.zip` files written to your Desktop (revealed in Finder when done). If the archive exceeds 24 MB, the collector automatically splits it into 2–3 GitHub-uploadable `.zip` parts.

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
5. **If internal APFS volumes fail to mount or Tahoe panics before userspace**, reboot into **macOS Recovery** through the same USB `EFI Boot` (`Option` -> `EFI Boot` -> Recovery), open **Utilities -> Terminal**, and run:

   ```sh
   zsh /Volumes/<USB>/Collect-OCLP-Diagnostics.command --out /Volumes/<USB>
   ```

   Running the collector (`v1.0.5+`) from RecoveryOS captures early `dmesg` (`AppleKeyStore _sep_enabled`, `AppleCredentialManager eosDeviceType`), `IODeviceTree:/efi/platform` (`apple-coprocessor-version`), NVRAM `aapl,panic-info`, read-only scans of all APFS `Preboot` `.im4m` manifests (even when the encrypted Data volume cannot mount), `ProxiedDevice-Bridge` / `PanicReporter` logs, and the USB's `opencore-*.txt` + `config.plist` onto your USB drive in one pass.
6. Otherwise, reboot back into your normal internal macOS install with the test USB still plugged in, run `Collect-OCLP-Diagnostics.command`, approve the optional admin prompt (or pass `--efi /Volumes/EFI`), attach any panic screen photo, and upload all generated `oclp-diag-*.zip` files.

## Testing Open-Source `T2TahoeFixup 1.1.0` (`T2-Tahoe-Test-EFI.zip`)

`T2-Tahoe-Test-EFI.zip` is a standalone external-USB DEBUG OpenCore profile bundling the open-source BSD-3-Clause `T2TahoeFixup 1.1.0` kext (`MinKernel=25.0.0`, `-t2dbg`, `msgbuf=1048576`) without `RestrictEvents.kext`, paired with the `x86legacyap` `Booter -> Patch` and native DataHub/SMBIOS preservation (`ProtocolOverrides -> DataHub=False`, `UpdateSMBIOS=False`, `Automatic=False`).

1. Format a spare USB drive as **GPT / FAT32** and copy the `EFI` folder from `T2-Tahoe-Test-EFI.zip` onto its `EFI` partition (along with `Collect-OCLP-Diagnostics.command`).
2. **Model-specific overrides** (included in `Model-Overrides/` inside the zip):
   - `MacBookPro15,1`: replace `EFI/OC/config.plist` with `Model-Overrides/MacBookPro15.1-config.plist` (adds iGPU `gpu-power-prefs`).
   - `iMacPro1,1`: replace `EFI/OC/config.plist` with `Model-Overrides/iMacPro1.1-config.plist` (enables `IOS3XeFamily.kext`).
   - All other dropped T2 models (`Macmini8,1`, `MacBookAir8,1/8,2/9,1`, `MacBookPro15,2/15,3/15,4/16,3`): use the default `EFI/OC/config.plist` directly.
3. Boot via **`Option` -> `EFI Boot`** into a **Tahoe installer, Tahoe Recovery, or external test Tahoe install**.
4. Capture diagnostics afterward (inside Tahoe if it reaches desktop, or inside Tahoe Recovery booted through the same USB EFI via `zsh /Volumes/<USB>/Collect-OCLP-Diagnostics.command --out /Volumes/<USB>`) so `t2_boot_signals.txt`, `dmesg`, `IODeviceTree:/efi/platform`, and `Lilu_*.txt` confirm `T2TahoeFixup` activation and `AppleKeyStore` `_sep_enabled=1`.

## Mode 3: Working or Test `BridgePatcher` Reference Capture

If you have already booted or tested **BridgePatcher** (or another Tahoe T2 boot setup) on an external test volume:

1. Run `Collect-OCLP-Diagnostics.command` with `sudo` / administrator privileges (`sudo zsh ./Collect-OCLP-Diagnostics.command` or approve the admin prompt) so the collector captures your EFI partition and all APFS `Preboot` volumes read-only along with `dmesg`, protected `/var/log`, and `ProxiedDevice-Bridge` / `PanicReporter` logs (or mount the EFI manually and pass `--efi /Volumes/EFI`).
2. If capturing an unbootable external test volume from macOS Recovery or another macOS install, pass `--target "/Volumes/<TestVolume>"` so target-volume `SystemVersion.plist`, `/Library/Extensions`, KDKs, panics, and logs are included too.
3. Upload the generated `oclp-diag-*.zip` file(s). It captures:
   - Sanitized `EFI/OC/config.plist` (`ACPI->Add`, `Kernel->Block/Patch/Add`, `NVRAM boot-args`, `SecureBootModel`) and kext version inventory
   - `opencore-*.txt` and `Lilu_*.txt` logs
   - Loaded kexts (`kmutil showloaded` / `kextstat`), `/Library/Extensions`, `csrutil status`, `authenticated-root status`, APFS snapshot layout, T2 ARV / `Preboot` `.im4m` manifest & `boot.efi` `SBGMFNS` status (`t2_arv_status.txt`), and `dmesg`
   - T2/SEP/Bridge IORegistry dumps, `/Library/Logs/DiagnosticReports` (`*.panic`, `*Bridge*`, `*SEP*`, `*.ips`), `/var/log`, and Unified Logs

## Privacy and Redaction

Before zipping, `Collect-OCLP-Diagnostics.command` automatically removes or replaces:
- `SystemSerialNumber`, `MLB`, `SystemUUID`, `ROM`, `BoardSerialNumber`, `IOPlatformSerialNumber`, `IOPlatformUUID`, Hardware UUID, Provisioning UDID, and USB serial numbers (across text logs, `config.plist`, and `ioreg` XML)
- MAC addresses, Find My / iCloud NVRAM tokens (`fmm-mobileme-token-*`), `OCLP-Spoofed-SN`, and `OCLP-Spoofed-MLB`
- Computer name, user full name, local hostname, Wi-Fi SSIDs/BSSIDs/passphrases, email addresses, and local `/Users/<username>` paths (preserving `/Users/Shared`)

You can unzip and inspect every file before uploading. See [tools/diagnostics/README.md](../tools/diagnostics/README.md) for all CLI flags and RecoveryOS instructions.

## Where to Post Your Bundle

Post your `oclp-diag-*.zip` file(s) (along with the paste-ready snippet from `SUMMARY.md`) on this repository's **Issues** tab:
- **Repository Issues**: https://github.com/cook0001/T2-OCLP-RnD/issues
  - Reply to the pinned **`[T2 OCLP R&D] Post Your T2 Mac Diagnostic Bundles Here`** thread, or open **New Issue -> T2 Mac Volunteer Data**.
  - Include your `hw.model`, capture mode (`Mode 1` / `Mode 2` / `Mode 3`), and macOS version(s) tested.
  - Attach all generated `.zip` parts if the collector split the bundle to stay under GitHub's 25 MB limit.

## Maintainer Quick Reference

Inspect any volunteer bundle (single `.zip`, split `.zip` parts, or extracted directory) and generate a draft `USBMaps/<Model>.plist` using the unified triage CLI:

```sh
# Print triage summary (including PCI/T2 devices, USB ports, EFI Kernel->Block/Patch/Add, panics) and export draft USB map
python3 tools/diagnostics/triage_bundle.py ~/Downloads/oclp-diag-*.zip --usb-out draft_usb.plist

# Machine-readable JSON summary
python3 tools/diagnostics/triage_bundle.py ~/Downloads/oclp-diag-*.zip --json

# Search across all logs without extracting
python3 tools/diagnostics/triage_bundle.py ~/Downloads/oclp-diag-*.zip --grep "AppleSEP|IOBufferCopy|Bridge" -i

# Audit redaction before archiving
python3 tools/diagnostics/triage_bundle.py ~/Downloads/oclp-diag-*.zip --check-redaction
```
