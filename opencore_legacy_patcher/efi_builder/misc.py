"""
misc.py: T2TahoeFixup, OpenCanopy picker, vaulting, and debug handling for OpenCore EFI builds.
"""

import shutil
import logging

from . import support
from .. import constants


# Verified against macOS Tahoe 26.7.3 (25G342) kernel, boot.efi, KDK kexts, and
# OSInstaller: these flags are absent, already default, counterproductive, or
# obsolete workaround leftovers and must be scrubbed on T2 builds.
_T2_DEAD_BOOT_ARGS = frozenset((
    "rddelay=10",
    "-disable_ext_panics",
    "nvme_shutdown_timestamp=0",
    "-oas_skip_attestation",
    "acm_panic_on_sep_response_timeout=0",
    "TSC_sync_margin=0",
    "forceRenderStandby=0",
    "ipc_control_port_options=0",
    "-amfipassbeta",
    "igfxfw=2",
    "igfxgl=1",
    "-igfxvesa",
    "-wegoff",
    "-t2tahoeforce",
    "igfxonln=1",
    "amfi=0x80",
))

_DB_REBOOT_ALWAYS = 0x100000


def _is_t2_panic_halting_debug_arg(arg: str) -> bool:
    """
    Return True for any non-zero debug= boot-arg lacking DB_REBOOT_ALWAYS (0x100000).
    Such flags set _panicDebugging=1 in XNU when untrusted kexts are allowed, skipping
    AppleSMC kPEPanicEnd ('LGPE'), dropping the BridgeOS panic log, and halting until
    forced power-off (which can wedge T2 AppleKeyStore sks).
    """
    if not arg.startswith("debug="):
        return False
    raw_val = arg.split("=", 1)[1]
    try:
        debug_val = int(raw_val, 0)
    except ValueError:
        return True
    return debug_val != 0 and (debug_val & _DB_REBOOT_ALWAYS) == 0


class BuildMiscellaneous:
    """
    Configures T2TahoeFixup, OpenCanopy UI, Vaulting, debug options, and clean NVRAM boot-args.
    """

    def __init__(self, model: str, global_constants: constants.Constants, config: dict) -> None:
        self.model: str = model
        self.config: dict = config
        self.constants: constants.Constants = global_constants

        self._build()

    def _build(self) -> None:
        self._debug_handling()
        self._general_oc_handling()
        self._t2_handling()

    def _debug_handling(self) -> None:
        """
        Apply optional verbose boot, kext debugging, and OpenCore debug logging.
        """
        if self.constants.verbose_debug is True:
            logging.info("- Enabling Verbose boot")
            self.config["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["boot-args"] += " -v"

        if self.constants.kext_debug is True:
            logging.info("- Enabling DEBUG Kexts")
            self.config["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["boot-args"] += " -liludbgall liludump=90"
            support.BuildSupport(self.model, self.constants, self.config).enable_kext(
                "DebugEnhancer.kext", self.constants.debugenhancer_version, self.constants.debugenhancer_path
            )

        if self.constants.opencore_debug is True:
            logging.info("- Enabling DEBUG OpenCore")
            self.config["Misc"]["Debug"]["Target"] = 0x43
            self.config["Misc"]["Debug"]["DisplayLevel"] = 0x80000042

    def _general_oc_handling(self) -> None:
        """
        Configure OpenCanopy GUI, core OpenCore drivers, picker behavior, and Vaulting.
        """
        logging.info("- Adding OpenCanopy GUI")
        shutil.copy(self.constants.gui_path, self.constants.oc_folder)
        builder = support.BuildSupport(self.model, self.constants, self.config)
        builder.get_efi_binary_by_path("OpenCanopy.efi", "UEFI", "Drivers")["Enabled"] = True
        builder.get_efi_binary_by_path("OpenRuntime.efi", "UEFI", "Drivers")["Enabled"] = True
        builder.get_efi_binary_by_path("OpenLinuxBoot.efi", "UEFI", "Drivers")["Enabled"] = True
        builder.get_efi_binary_by_path("ResetNvramEntry.efi", "UEFI", "Drivers")["Enabled"] = True

        if self.constants.showpicker is False:
            logging.info("- Hiding OpenCore picker")
            self.config["Misc"]["Boot"]["ShowPicker"] = False

        if self.constants.oc_timeout != 5:
            logging.info(f"- Setting custom OpenCore picker timeout to {self.constants.oc_timeout} seconds")
            self.config["Misc"]["Boot"]["Timeout"] = self.constants.oc_timeout

        if self.constants.vault is True:
            logging.info("- Setting Vault configuration")
            self.config["Misc"]["Security"]["Vault"] = "Secure"

    def _append_boot_args(self, args: list[str]) -> bool:
        apple_nvram = self.config["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]
        existing = apple_nvram.get("boot-args", "").split()
        missing = [arg for arg in dict.fromkeys(args) if arg not in existing]
        if missing:
            apple_nvram["boot-args"] = (apple_nvram.get("boot-args", "") + " " + " ".join(missing)).strip()
        return bool(missing)

    def _t2_handling(self) -> None:
        """
        Inject T2TahoeFixup, append -no_compat_check, scrub dead/panic-halting boot-args,
        and clear stale legacy NVRAM keys on boot.
        """
        logging.info(f"- Applying Apple T2 Tahoe configuration for {self.model}")
        builder = support.BuildSupport(self.model, self.constants, self.config)
        apple_nvram_uuid = "7C436110-AB2A-4BBB-A880-FE41995C9F82"
        apple_nvram = self.config["NVRAM"]["Add"][apple_nvram_uuid]

        builder.enable_t2tahoefixup()
        self._append_boot_args(["-no_compat_check"])

        cleaned_args = [
            arg for arg in apple_nvram.get("boot-args", "").split()
            if arg not in _T2_DEAD_BOOT_ARGS
            and not arg.startswith("agdpmod=")
            and not _is_t2_panic_halting_debug_arg(arg)
        ]
        apple_nvram["boot-args"] = " ".join(dict.fromkeys(cleaned_args))

        # Never write read-only 4D1EDE05-...:BridgeOSHardwareModel to NVRAM flash (rejected
        # with Security Violation on T2 UEFI; T2TahoeFixup serves target identity in memory).
        # Scrub stale legacy keys and any leftover macOS hibernation state so boot.efi
        # CheckHibernate does not hit #[EB|H:FAIL] -> #[EB|STOP] 0x1C with HibernateMode=None.
        nvram_delete = self.config.setdefault("NVRAM", {}).setdefault("Delete", {})
        apple_delete = nvram_delete.setdefault(apple_nvram_uuid, [])
        for key in (
            "boot-args",
            "BridgeOSHardwareModel",
            "IAS_ENV_SKIP_ATTESTATION",
            "boot-image",
            "boot-image-key",
            "boot-signature",
            "IOHibernateRTCVariables",
        ):
            if key not in apple_delete:
                apple_delete.append(key)
