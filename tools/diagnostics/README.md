# OCLP Diagnostic Collector

Read-only diagnostic bundle collector for troubleshooting OpenCore Legacy Patcher issues across macOS 10.13 through macOS 26 (Tahoe) and macOS Recovery.

`Collect-OCLP-Diagnostics.command` runs using only built-in macOS `zsh` and system utilities. It does not require Python or Xcode Command Line Tools, and it never uploads anything automatically.

## Collecting a Diagnostic Bundle

### On a Running Mac

1. Download `T2-Native-Capture-Kit.zip` (or a model-specific `<Model>-Diag-EFI.zip`) from the [t2-volunteer-kit-v1 release](https://github.com/cook0001/T2-OCLP-RnD/releases/tag/t2-volunteer-kit-v1), unzip it, and double-click `Collect-OCLP-Diagnostics.command` (if macOS blocks the first launch, right-click -> Open), or run in Terminal:

   ```sh
   curl -fsSLO https://github.com/cook0001/T2-OCLP-RnD/releases/download/t2-volunteer-kit-v1/Collect-OCLP-Diagnostics.command
   zsh ./Collect-OCLP-Diagnostics.command
   ```

2. Follow the brief prompts:
   - Issue stage and optional short description (written to `SUMMARY.md` inside the archive).
   - Administrator (`sudo`) privilege prompt: full T2 capture requires `sudo` / administrator privileges on normal macOS to mount unmounted EFI and all APFS `Preboot` partitions read-only (`nobrowse`, unmounted immediately afterward), read `dmesg` (`t2_boot_signals.txt`), copy protected `/var/log` files, and read root-only `ProxiedDevice-Bridge` / `PanicReporter` logs. Pass `--sudo` or run `sudo zsh ./Collect-OCLP-Diagnostics.command` to elevate up front; skipping still captures unprivileged hardware specs, OCLP logs, user crash reports, and Unified Logs.
   - Optional screenshot step: capture all displays, select a specific window or region, attach existing screenshots or phone photos (for example, a verbose boot panic screen), or skip.
     On macOS 10.15+, capturing windows belonging to other apps requires Screen Recording permission for Terminal in System Settings -> Privacy & Security. If only your desktop wallpaper appears, grant access or choose the attach-existing-file option.

3. When finished, the `.zip` archive is saved to your Desktop and revealed in Finder. If the bundle exceeds 24 MB, the script automatically splits it into a small number of GitHub-uploadable `.zip` parts (typically 2–3 files: core diagnostics plus unified log parts); attach all generated `.zip` files to your GitHub issue (pass `--no-split` to force a single zip).

### In macOS Recovery or for an Unbootable Volume

If macOS will not boot, open Terminal in macOS Recovery and run the script from a USB drive:

```sh
zsh /Volumes/MyUSB/Collect-OCLP-Diagnostics.command --out /Volumes/MyUSB
```

In RecoveryOS, Terminal already runs as `root` (`sudo` is not needed), and the collector skips GUI dialogs and screenshots, runs in Terminal, saves automatically to the USB/script volume (or prompts for a writable volume under `/Volumes/`), and prompts to select an installed macOS volume under `/Volumes/` (or pass `--target "/Volumes/Macintosh HD"` directly). All APFS `Preboot` volumes are scanned read-only even if encrypted internal Data volumes cannot mount.

### Common CLI Options

```sh
# Unattended capture with an offline target volume and an existing panic photo
zsh ./Collect-OCLP-Diagnostics.command \
  --non-interactive \
  --no-sudo \
  --target "/Volumes/Macintosh HD" \
  --attach ~/Desktop/panic_photo.jpg \
  --stage "Booting macOS (pre-login / kernel panic)" \
  --note "Hangs after AppleKeyStore" \
  --out ~/Desktop

# Skip the full unfiltered unified log for a smaller, faster run
zsh ./Collect-OCLP-Diagnostics.command --no-unified-log

# Include Apple's full sysdiagnose (large, slow, and unredacted binary archive)
zsh ./Collect-OCLP-Diagnostics.command --sysdiagnose
```

Run `zsh ./Collect-OCLP-Diagnostics.command --help` for all flags.

## What Is Collected

- `SUMMARY.md` and `manifest.json`: system snapshot, user-reported stage/note, section statuses, and a paste-ready GitHub issue snippet.
- `hardware/`: `hardware_summary.txt`, `sysctl.txt`, full `system_profiler.txt`, and sanitized IORegistry XML/text dumps (`IOPCIDevice`, `IODeviceTree`, `AppleUSBXHCIPCI`/`AppleUSBXHCI`/`AppleUSBHostController`/`IOUSBHostDevice`, graphics/display, audio/network, and T2/Bridge services including `BridgeAudioCommunication`).
- `system/`: OS version, SIP, Authenticated Root, FileVault, Gatekeeper, `nvram -p`, `t2_arv_status.txt` (T2 `HardwareModel`/`AppleSecureBootPolicy` NVRAM with `ApECID` redacted, `IODeviceTree:/chosen`, `IODeviceTree:/efi/platform` with `apple-coprocessor-version`, live and read-only all-APFS `Preboot` `OS.dmg.root_hash.*.im4m` manifests, `aapl,panic-info` presence, and `boot.efi` `SBGMFNS` pattern match check), `aapl_panic_info.txt` (decoded NVRAM panic info when present), `t2_boot_signals.txt` (filtered `AppleKeyStore`, `AppleCredentialManager`, `AppleSEPManager`, `apfs_keybag`, `EFFACER_service`, and `T2TahoeFixup` lines from `dmesg` and kernel boot logs), `pmset`, `diskutil list`/`apfs list`/snapshots, loaded kexts, `/Library/Extensions`, launch items, and `dmesg` (when elevated).
- `oclp/`: booted OpenCore/OCLP/BridgePatcher NVRAM state, installed app versions (`BridgePatcher.app`, `OpenCore-Patcher-T2.app`, `OpenCore-Patcher.app`), `/System/Library/CoreServices/BridgePatcher.plist` and `OpenCore-Legacy-Patcher.plist`, KDK and Metallib inventory, sanitized global settings (`.com.bridgepatcher.bridgepatcher.plist` and `.com.dortania.opencore-legacy-patcher.plist`), and recent patcher logs.
- `efi/`: sanitized `EFI/OC/config.plist`, ACPI/Drivers/Tools/Kexts inventory with kext versions, and `opencore-*.txt` / `Lilu_*.txt` logs from mounted or temporarily read-only-mounted EFI partitions.
- `logs/`: recent kernel panics (`.panic`, `.ips`), `*Bridge*`/`*SEP*` diagnostic reports, `.gpuRestart`, crash reports, `/var/log/{install,system,wifi,fsck_apfs}.log`, full-boot kernel Unified Log (`kernel_full_boot.log`), subsystem-filtered slices (`kernel_and_kexts`, `graphics_and_metal`, `hardware_io`, `oclp_and_installer`), and the full unfiltered Unified Log (default last 3h, configurable via `--log-window`, plain text).
- `offline_target/` (optional): target volume `SystemVersion.plist`, root patch manifest, OCLP logs, crash reports, and `/var/log`.
- `screenshots/` (optional): captured screenshots and user-attached images.

## Privacy and Redaction

Before creating the `.zip`, the script automatically removes or replaces:

- `SystemSerialNumber`, `MLB`, `SystemUUID`, `ROM`, `BoardSerialNumber`, `IOPlatformSerialNumber`, `IOPlatformUUID`, Hardware UUID, Provisioning UDID, and USB serial numbers (across text logs, `config.plist`, and `ioreg` XML).
- MAC addresses, Bluetooth controller info, Find My / iCloud NVRAM tokens (`fmm-mobileme-token-*`), `OCLP-Spoofed-SN`, and `OCLP-Spoofed-MLB`.
- Computer name, user full name, local hostname, Wi-Fi SSIDs/BSSIDs/passphrases, network signatures, email addresses, and `/Users/<username>` paths (while keeping `/Users/Shared` intact).

Users can unzip and inspect every file before uploading. Note that `--sysdiagnose` is opt-in only and produces Apple's binary archive, which cannot be text-redacted.

## Maintainer Triage CLI

Inspect any user-submitted `.zip` (or multiple split `.zip` parts, or an extracted directory) with `triage_bundle.py`:

```sh
# Print a structured triage summary (works across split zip parts)
python3 tools/diagnostics/triage_bundle.py ~/Downloads/oclp-diag-*.zip

# Output machine-readable JSON
python3 tools/diagnostics/triage_bundle.py ~/Downloads/oclp-diag-*.zip --json

# Search across all logs inside the zip(s) without extracting
python3 tools/diagnostics/triage_bundle.py ~/Downloads/oclp-diag-*.zip --grep "AMFI|GPU Reset" -i

# Merge split parts into a single directory
python3 tools/diagnostics/triage_bundle.py ~/Downloads/oclp-diag-*.zip --extract /tmp/case1

# Extract a draft USBMaps/<Model>.plist from captured XHCI IORegistry XML
python3 tools/diagnostics/triage_bundle.py ~/Downloads/oclp-diag-*.zip --usb-out draft_usb.plist

# Audit a bundle for unredacted personal identifiers
python3 tools/diagnostics/triage_bundle.py ~/Downloads/oclp-diag-*.zip --check-redaction
```
