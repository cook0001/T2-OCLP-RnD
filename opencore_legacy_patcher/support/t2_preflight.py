"""
t2_preflight.py: Read-only pre-flight checks for Apple T2 Macs before macOS Tahoe
OpenCore builds and installations.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from ..detections import ioreg
from . import t2_wifi_firmware, utilities

logger = logging.getLogger(__name__)

APPLE_SECURE_BOOT_GUID = "94B73556-2197-4702-82A8-3E1337DAFBFB"
APPLE_STARTUP_MGR_GUID = "5EEB160F-45FB-4CE9-B4E3-610359ABF6F8"
APPLE_IGNITION_GUID = "40A0DDD2-77F8-4392-B4A3-1E7304206516"
APPLE_BOOT_GUID = "7C436110-AB2A-4BBB-A880-FE41995C9F82"

T2_COPROCESSOR_VERSION = 0x20000

_BRIDGE_BUILD_RE = re.compile(r"^(\d+)[A-Z]")
_IBRIDGE_ROM_RE = re.compile(r"iBridge:\s*(\d+)\.")


@dataclass(frozen=True)
class T2HostState:
    """Snapshot of read-only T2 hardware, firmware, and NVRAM state."""

    host_model: str
    coprocessor_version: int | None = None
    secure_boot_policy: int | None = None
    hardware_model: str | None = None
    bridge_build: str | None = None
    boot_rom_version: str | None = None
    bos_update_started: bool = False
    ignition_failure_present: bool = False
    failed_boot_policy: int | None = None
    failed_boot_volume_uuid: str | None = None
    activation_lock_present: bool = False
    filevault_enabled: bool | None = None
    apple_vtd_attached: bool | None = None
    t2_wifi_firmware_staged: bool | None = None
    sip_status: int | None = None
    ssv_sealed: bool | None = None


@dataclass
class T2PreflightResult:
    """Evaluated T2 pre-flight status with hard blockers and warnings."""

    status: str  # "not_applicable", "pass", "warn", "block"
    blocks: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    bridge_train: int | None = None

    @property
    def blocked(self) -> bool:
        return self.status == "block" or bool(self.blocks)


def parse_bridge_train(bridge_build: str | None, boot_rom_version: str | None = None) -> int | None:
    """Extract numeric bridgeOS major train (e.g. 23 from '23P2048' or 'iBridge: 23.16...')."""
    if bridge_build:
        match = _BRIDGE_BUILD_RE.match(bridge_build.strip())
        if match:
            return int(match.group(1))
    if boot_rom_version:
        match = _IBRIDGE_ROM_RE.search(boot_rom_version)
        if match:
            return int(match.group(1))
    return None


def _nvram_int(variable: str, guid: str) -> int | None:
    raw = utilities.get_nvram(variable, guid, decode=False)
    if isinstance(raw, bytes) and raw:
        return int.from_bytes(raw, byteorder="little")
    if isinstance(raw, int):
        return raw
    return None


def _read_coprocessor_version() -> int | None:
    entry = ioreg.IORegistryEntryFromPath(ioreg.kIOMasterPortDefault, b"IODeviceTree:/efi/platform")
    if not entry:
        return None
    try:
        value = ioreg.IORegistryEntryCreateCFProperty(
            entry, "apple-coprocessor-version", ioreg.kCFAllocatorDefault, ioreg.kNilOptions
        )
        if not value:
            return None
        native = ioreg.corefoundation_to_native(value)
        if isinstance(native, bytes) and native:
            return int.from_bytes(native, byteorder="little")
        if isinstance(native, int):
            return native
        return None
    finally:
        ioreg.IOObjectRelease(entry)


def _probe_sp_ibridge() -> tuple[str | None, str | None]:
    try:
        proc = subprocess.run(
            ["/usr/sbin/system_profiler", "SPiBridgeDataType", "-json"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return None, None
        entries = json.loads(proc.stdout).get("SPiBridgeDataType") or []
        if not entries:
            return None, None
        rec = entries[0]
        bridge_build = rec.get("ibridge_build") or None
        boot_rom = rec.get("ibridge_boot_rom_version") or None
        return bridge_build, boot_rom
    except (subprocess.SubprocessError, OSError, json.JSONDecodeError, ValueError) as exc:
        logger.debug("t2_preflight: SPiBridgeDataType probe failed: %s", exc)
        return None, None


def _probe_filevault() -> bool | None:
    try:
        proc = subprocess.run(
            ["/usr/bin/fdesetup", "status"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        if "FileVault is On" in out:
            return True
        if "FileVault is Off" in out:
            return False
    except (subprocess.SubprocessError, OSError) as exc:
        logger.debug("t2_preflight: fdesetup probe failed: %s", exc)
    return None


def _probe_apple_vtd() -> bool | None:
    try:
        proc = subprocess.run(
            ["/usr/sbin/ioreg", "-c", "AppleVTD", "-r", "-d", "1"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0:
            return None
        return "<class AppleVTD," in (proc.stdout or "")
    except (subprocess.SubprocessError, OSError) as exc:
        logger.debug("t2_preflight: AppleVTD probe failed: %s", exc)
        return None


def _probe_ssv_sealed() -> bool | None:
    try:
        proc = subprocess.run(
            ["/usr/sbin/diskutil", "apfs", "list"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0:
            return None
        for line in (proc.stdout or "").splitlines():
            if "Snapshot Sealed:" in line:
                value = line.split("Snapshot Sealed:", 1)[1].strip().lower()
                if value == "yes":
                    return True
                if value == "no":
                    return False
    except (subprocess.SubprocessError, OSError) as exc:
        logger.debug("t2_preflight: APFS seal probe failed: %s", exc)
    return None


def _probe_t2_wifi_staged(host_model: str) -> bool | None:
    spec = t2_wifi_firmware.get_model_wifi_spec(host_model)
    if spec is None:
        return None
    _, subdir, verified = spec
    if not verified:
        return False
    dest_dir = Path("/") / t2_wifi_firmware.LOCAL_WIFI_FIRMWARE_ROOT / subdir
    if not dest_dir.is_dir():
        return False
    return t2_wifi_firmware.verify_firmware_dir(subdir, dest_dir).ok


def probe_t2_host_state(host_model: str) -> T2HostState:
    """Collect read-only T2 hardware/firmware state from the live macOS host."""
    bridge_build, boot_rom = _probe_sp_ibridge()
    hw_model = utilities.get_nvram("HardwareModel", APPLE_SECURE_BOOT_GUID, decode=True)
    if isinstance(hw_model, str):
        hw_model = hw_model.rstrip("\x00").strip() or None
    else:
        hw_model = None

    failed_uuid = utilities.get_nvram("AppleFailedBootVolumeUUID", APPLE_STARTUP_MGR_GUID, decode=True)
    if isinstance(failed_uuid, str):
        failed_uuid = failed_uuid.rstrip("\x00").strip() or None
    else:
        failed_uuid = None

    bos_started = (
        utilities.get_nvram("BOSUpdateStarted", APPLE_BOOT_GUID, decode=False) is not None
        or utilities.get_nvram("BOSUpdateStarted", APPLE_IGNITION_GUID, decode=False) is not None
    )
    ignition_failure = any(
        utilities.get_nvram(key, APPLE_IGNITION_GUID, decode=False) is not None
        for key in (
            "ignition-failure",
            "ignition-failure-boot",
            "ignition-failure-code",
            "ignition-failure-reason",
            "ignition-failure-stage",
        )
    )

    return T2HostState(
        host_model=host_model,
        coprocessor_version=_read_coprocessor_version(),
        secure_boot_policy=_nvram_int("AppleSecureBootPolicy", APPLE_SECURE_BOOT_GUID),
        hardware_model=hw_model,
        bridge_build=bridge_build,
        boot_rom_version=boot_rom,
        bos_update_started=bos_started,
        ignition_failure_present=ignition_failure,
        failed_boot_policy=_nvram_int("AppleFailedBootPolicy", APPLE_STARTUP_MGR_GUID),
        failed_boot_volume_uuid=failed_uuid,
        activation_lock_present=utilities.get_nvram(
            "fmm-mobileme-token-FMM-BridgeHasAccount", APPLE_BOOT_GUID, decode=False
        ) is not None,
        filevault_enabled=_probe_filevault(),
        apple_vtd_attached=_probe_apple_vtd(),
        t2_wifi_firmware_staged=_probe_t2_wifi_staged(host_model),
        sip_status=utilities.get_sip_status(),
        ssv_sealed=_probe_ssv_sealed(),
    )


def evaluate_t2_preflight(
    state: T2HostState,
    target_model: str,
) -> T2PreflightResult:
    """Evaluate read-only T2 host state and classify blockers vs warnings."""
    if not utilities.is_unsupported_t2_mac(target_model) or target_model != state.host_model:
        return T2PreflightResult(status="not_applicable")

    blocks: list[str] = []
    warnings: list[str] = []

    if state.coprocessor_version is not None and state.coprocessor_version != T2_COPROCESSOR_VERSION:
        blocks.append(
            f"Unexpected apple-coprocessor-version 0x{state.coprocessor_version:x} (expected 0x20000). "
            "Check that OpenCore UEFI -> ProtocolOverrides -> DataHub is disabled so native T2 firmware "
            "properties are preserved."
        )
    elif state.coprocessor_version is None:
        warnings.append(
            "Could not read IODeviceTree:/efi/platform/apple-coprocessor-version. Ensure OpenCore "
            "UEFI -> ProtocolOverrides -> DataHub is false on T2 Macs so hardware SEP remains active."
        )

    if state.secure_boot_policy is None:
        blocks.append(
            "Could not read 94B73556-...:AppleSecureBootPolicy from NVRAM. Ensure OpenCore is not "
            "deleting or blocking the Apple Secure Boot NVRAM GUID."
        )
    elif state.secure_boot_policy != 0:
        policy_name = {1: "Medium Security", 2: "Full Security"}.get(
            state.secure_boot_policy, f"0x{state.secure_boot_policy:02x}"
        )
        blocks.append(
            f"Startup Security Utility is set to {policy_name} (AppleSecureBootPolicy=0x{state.secure_boot_policy:02x}). "
            "Boot into macOS Recovery (Cmd+R), open Utilities -> Startup Security Utility, and set "
            "Secure Boot to 'No Security' and Allowed Boot Media to 'Allow booting from external or removable media'."
        )

    if state.hardware_model and "x86legacy" in state.hardware_model.lower() and state.secure_boot_policy != 0:
        blocks.append(
            "HardwareModel reports x86legacyap without No Security (0x00), indicating OpenCore "
            "SecureBootModel is overriding real T2 Secure Boot. Keep SecureBootModel set to Disabled."
        )

    if state.bos_update_started or state.ignition_failure_present:
        blocks.append(
            "Interrupted bridgeOS update state (BOSUpdateStarted / ignition-failure) is present in NVRAM. "
            "Finish updating your last supported macOS or perform a DFU Revive (not Restore) before proceeding."
        )

    if state.failed_boot_policy is not None:
        blocks.append(
            f"Startup Manager recorded AppleFailedBootPolicy=0x{state.failed_boot_policy:02x} under "
            "5EEB160F-... (triggers Boot Recovery Assistant's software update prompt). Update bridgeOS "
            "via your last supported OS / DFU Revive or clear 5EEB160F-... before booting the installer."
        )

    if state.apple_vtd_attached is False:
        blocks.append(
            "AppleVTD IOMMU is not attached. Ensure both DisableIoMapper and DisableIoMapperMapping "
            "are false in OpenCore so T2 SEPM, BCE, Audio, and ANS2 DMA remain intact."
        )

    bridge_train = parse_bridge_train(state.bridge_build, state.boot_rom_version)
    if bridge_train is not None:
        label = state.bridge_build or f"{bridge_train}P"
        if bridge_train < 22:
            blocks.append(
                f"T2 bridgeOS ({label}) is pre-22P. Install the latest updates on your last supported "
                "native macOS or perform a DFU Revive (never DFU Restore) before installing macOS Tahoe."
            )
        elif bridge_train == 22:
            warnings.append(
                f"T2 bridgeOS ({label}) is older than 23P/24P. Update your last supported native macOS "
                "first, or perform a DFU Revive (never DFU Restore) if BridgeAudio or VHCI fails on Tahoe."
            )
        elif bridge_train == 23:
            warnings.append(
                f"T2 bridgeOS ({label}) is below Tahoe's 24P target. If you encounter BridgeAudio v3 or "
                "AppleUSBVHCI 0x0071 errors after installing Tahoe, perform a DFU Revive (never DFU Restore)."
            )
    else:
        warnings.append(
            "Could not read live bridgeOS build from SPiBridgeDataType. Make sure the latest updates "
            "for your last supported native macOS are installed before upgrading to Tahoe."
        )

    if state.activation_lock_present:
        warnings.append(
            "Find My Mac / Activation Lock is active on this T2 chip. If you ever need to update "
            "bridgeOS from a second Mac, use DFU Revive only (never DFU Restore, which erases the "
            "internal SSD/SEP keys and triggers Activation Lock)."
        )

    if state.sip_status is not None and state.sip_status != 0:
        warnings.append(
            f"System Integrity Protection (SIP) is modified (0x{state.sip_status:x}). "
            "OpenCore Legacy Patcher T2 does not use root patching; keeping SIP fully enabled (0x0) is recommended."
        )

    if state.ssv_sealed is False:
        warnings.append(
            "The booted APFS System Volume snapshot is unsealed. OpenCore Legacy Patcher T2 does not patch "
            "the root volume; a clean sealed macOS volume keeps SSV, FileVault, and Touch ID intact."
        )

    wifi_spec = t2_wifi_firmware.get_model_wifi_spec(target_model)
    if wifi_spec is not None:
        chip, subdir, verified = wifi_spec
        if verified:
            if state.t2_wifi_firmware_staged is False:
                warnings.append(
                    f"{target_model} ({chip}) uses SSV-safe local Wi-Fi firmware under "
                    f"/usr/local/share/firmware/wifi/{subdir}/ (keeps SSV, FileVault, and Touch ID intact). "
                    "Before booting macOS Tahoe, stage your local pre-Tahoe donor firmware using "
                    "'T2 Pre-Flight & Wi-Fi' or '--stage_t2_wifi'."
                )
        else:
            warnings.append(
                f"{target_model} ({chip}) lost stock Wi-Fi drivers in macOS Tahoe and verified donor "
                "hashes are not yet in T2WLANHashstore v1.2.0. Use Ethernet or a USB Wi-Fi adapter "
                "to keep SSV, FileVault, and Touch ID intact."
            )

    if blocks:
        status = "block"
    elif warnings:
        status = "warn"
    else:
        status = "pass"

    return T2PreflightResult(
        status=status,
        blocks=blocks,
        warnings=warnings,
        bridge_train=bridge_train,
    )


def run_t2_preflight(target_model: str, host_model: str) -> T2PreflightResult:
    """Probe the live host (only when targeting the same Tahoe-dropped T2 model) and evaluate pre-flight gates."""
    if not utilities.is_unsupported_t2_mac(target_model) or target_model != host_model:
        return T2PreflightResult(status="not_applicable")
    state = probe_t2_host_state(host_model)
    return evaluate_t2_preflight(state, target_model)


def format_preflight_summary(result: T2PreflightResult) -> str:
    """Render blockers and warnings into concise plain text for logs and dialogs."""
    lines: list[str] = []
    if result.blocks:
        lines.append("Required before continuing:")
        for item in result.blocks:
            lines.append(f"- {item}")
    if result.warnings:
        if lines:
            lines.append("")
        lines.append("Notes & warnings:")
        for item in result.warnings:
            lines.append(f"- {item}")
    return "\n".join(lines)


def format_preflight_report(state: T2HostState, result: T2PreflightResult) -> str:
    """Render live host metrics together with pre-flight blockers and warnings."""
    sb_map = {0: "No Security (0x00)", 1: "Medium Security (0x01)", 2: "Full Security (0x02)"}
    if state.secure_boot_policy is None:
        sb_label = "Unavailable"
    else:
        sb_label = sb_map.get(state.secure_boot_policy, f"0x{state.secure_boot_policy:02x}")

    coproc_label = f"0x{state.coprocessor_version:x}" if state.coprocessor_version is not None else "Unavailable"
    bridge_label = state.bridge_build or state.boot_rom_version or "Unavailable"
    vtd_label = {True: "Attached", False: "Not attached"}.get(state.apple_vtd_attached, "Unavailable")
    fv_label = {True: "On", False: "Off"}.get(state.filevault_enabled, "Unavailable")
    if state.sip_status is None:
        sip_label = "Unavailable"
    elif state.sip_status == 0:
        sip_label = "Enabled (0x0)"
    else:
        sip_label = f"Modified (0x{state.sip_status:x})"
    ssv_label = {True: "Sealed", False: "Unsealed"}.get(state.ssv_sealed, "Unavailable")

    lines = [
        f"Host Model: {state.host_model}",
        f"T2 Coprocessor: {coproc_label}",
        f"Startup Security Policy: {sb_label}",
        f"bridgeOS: {bridge_label}",
        f"AppleVTD IOMMU: {vtd_label}",
        f"System Integrity Protection (SIP): {sip_label}",
        f"APFS Signed System Volume (SSV): {ssv_label}",
        f"FileVault: {fv_label}",
    ]
    if state.t2_wifi_firmware_staged is not None:
        wifi_spec = t2_wifi_firmware.get_model_wifi_spec(state.host_model)
        chip_label = wifi_spec[0] if wifi_spec is not None else "T2"
        wifi_label = "Staged & verified" if state.t2_wifi_firmware_staged else "Not staged"
        lines.append(f"{chip_label} Wi-Fi Firmware: {wifi_label}")

    summary = format_preflight_summary(result)
    if summary:
        lines.append("")
        lines.append(summary)
    elif result.status == "pass":
        lines.append("")
        lines.append("All T2 pre-flight checks passed.")
    return "\n".join(lines)
