"""
security.py: Class for handling macOS Security Patches, invocation from build.py
"""

import logging
import binascii

from . import support

from .. import constants

from ..support import utilities
from ..detections import device_probe

from ..datasets import (
    smbios_data,
    os_data
)


class BuildSecurity:
    """
    Build Library for Security Patch Support

    Invoke from build.py
    """

    def __init__(self, model: str, global_constants: constants.Constants, config: dict) -> None:
        self.model: str = model
        self.config: dict = config
        self.constants: constants.Constants = global_constants
        self.computer: device_probe.Computer = self.constants.computer

        self._build()


    def _build(self) -> None:
        """
        Kick off Security Build Process
        """

        is_t2 = utilities.is_t2_mac(self.model, self.constants)

        if self.constants.sip_status is False or self.constants.custom_sip_value:
            if self.constants.custom_sip_value:
                logging.info(f"- Setting SIP value to: {self.constants.custom_sip_value}")
                self.config["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["csr-active-config"] = utilities.string_to_hex(self.constants.custom_sip_value.lstrip("0x"))
            elif self.constants.sip_status is False:
                logging.info("- Set SIP to allow Root Volume patching")
                self.config["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["csr-active-config"] = binascii.unhexlify("03080000")

            if not is_t2:
                # Work-around 12.3 bug where Electron apps no longer launch with SIP lowered
                logging.info("- Adding ipc_control_port_options=0 to boot-args")
                self.config["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["boot-args"] += " ipc_control_port_options=0"
                # Adds AutoPkgInstaller for Automatic OpenCore-Patcher installation
                # Only install if running the GUI (AutoPkg-Assets.pkg requires the GUI)
                if self.constants.wxpython_variant is True:
                    support.BuildSupport(self.model, self.constants, self.config).enable_kext("AutoPkgInstaller.kext", self.constants.autopkg_version, self.constants.autopkg_path)

                # Patch _apfs_filevault_allowed for broken APFS seals on root-patched non-T2 systems
                logging.info("- Allowing FileVault on Root Patched systems")
                support.BuildSupport(self.model, self.constants, self.config).get_item_by_kv(self.config["Kernel"]["Patch"], "Comment", "Force FileVault on Broken Seal")["Enabled"] = True
                self.config["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"]["OCLP-Settings"] += " -allow_fv"

                # Patch KC UUID panics due to RSR installation
                logging.info("- Enabling KC UUID mismatch patch")
                self.config["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["boot-args"] += " -nokcmismatchpanic"
                support.BuildSupport(self.model, self.constants, self.config).enable_kext("RSRHelper.kext", self.constants.rsrhelper_version, self.constants.rsrhelper_path)

        if not is_t2 and self.constants.disable_cs_lv is True:
            if self.constants.disable_amfi is True:
                logging.info("- Disabling AMFI")
                self.config["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["boot-args"] += " amfi=0x80"
            else:
                logging.info("- Disabling Library Validation")
            support.BuildSupport(self.model, self.constants, self.config).get_item_by_kv(self.config["Kernel"]["Patch"], "Comment", "Disable Library Validation Enforcement")["Enabled"] = True
            support.BuildSupport(self.model, self.constants, self.config).get_item_by_kv(self.config["Kernel"]["Patch"], "Comment", "Disable _csr_check() in _vnode_check_signature")["Enabled"] = True
            self.config["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"]["OCLP-Settings"] += " -allow_amfi"
            support.BuildSupport(self.model, self.constants, self.config).enable_kext("CSLVFixup.kext", self.constants.cslvfixup_version, self.constants.cslvfixup_path)

        if is_t2 or self.constants.secure_status is False:
            logging.info("- Disabling SecureBootModel")
            self.config["Misc"]["Security"]["SecureBootModel"] = "Disabled"
            if is_t2:
                self.config["Misc"]["Security"]["DmgLoading"] = "Any"
                self.config["Misc"]["Security"]["ApECID"] = 0

            model_info = smbios_data.smbios_dictionary.get(self.model, {})
            if (
                utilities.is_unsupported_t2_mac(self.model)
                or (
                    model_info.get("SecureBootModel") is not None
                    and model_info.get("Max OS Supported", os_data.os_data.max_os) < os_data.os_data.tahoe
                )
            ):
                # Tahoe removed per-model OS.dmg.root_hash.<model>ap.im4m manifests for
                # 2018-2019 T2 Macs (e.g. j174ap on Macmini8,1). boot.efi reads HardwareModel
                # from T2 NVRAM and fails EB.RH.LRH with Err(0xE), panicking apfs_vfsop_mount
                # with ENEEDAUTH (81). Redirecting to x86legacyap loads the shared Apple-signed
                # manifest validated natively by AppleImage4 __chip_x86_ap_void under No Security.
                logging.info("- Redirecting T2 ARV root-hash manifest lookup to x86legacyap")
                support.BuildSupport(self.model, self.constants, self.config).get_item_by_kv(
                    self.config["Booter"]["Patch"],
                    "Comment",
                    "Redirect T2 ARV root-hash manifest to x86legacyap",
                )["Enabled"] = True

        # T2 Macs do not receive root patches on Tahoe (SSV remains sealed) and must never
        # load AMFIPass.kext or weaken AMFI.
        if not is_t2 and smbios_data.smbios_dictionary[self.model]["Max OS Supported"] < os_data.os_data.sonoma:
            logging.info("- Enabling AMFIPass")
            support.BuildSupport(self.model, self.constants, self.config).enable_kext("AMFIPass.kext", self.constants.amfipass_version, self.constants.amfipass_path)
