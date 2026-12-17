"""
firmware.py: Firmware, booter, APFS driver, display, and T2 hardware options for OpenCore EFI builds.
"""

import shutil
import logging

from pathlib import Path

from . import support
from .. import constants
from ..datasets import smbios_data


class BuildFirmware:
    """
    Configures firmware drivers, Booter patches, display chainloading, and T2 hardware quirks.
    """

    def __init__(self, model: str, global_constants: constants.Constants, config: dict) -> None:
        self.model: str = model
        self.config: dict = config
        self.constants: constants.Constants = global_constants

        self._build()

    def _build(self) -> None:
        self._booter_patches()
        self._firmware_driver_handling()
        self._dual_dp_handling()
        self._hardware_options_handling()

    def _booter_patches(self) -> None:
        """
        Enable native-SMBIOS boot.efi compatibility and boot logo patches.
        """
        builder = support.BuildSupport(self.model, self.constants, self.config)

        logging.info("- Enabling Board ID exemption patch")
        builder.get_item_by_kv(self.config["Booter"]["Patch"], "Comment", "Skip Board ID check")["Enabled"] = True

        logging.info("- Enabling Boot Logo patch")
        builder.get_item_by_kv(self.config["Booter"]["Patch"], "Comment", "Patch SkipLogo")["Enabled"] = True

    def _firmware_driver_handling(self) -> None:
        """
        Configure UEFI APFS driver for macOS 26 FileVault 2 compatibility and remove unused OpenCore drivers.
        """
        # macOS 26's APFS EFI driver breaks FileVault 2 under OpenCore; use the macOS 15 aligned driver.
        logging.info("- Enabling macOS 26 FileVault 2 support (apfs_aligned.efi)")
        self.config["UEFI"]["APFS"]["EnableJumpstart"] = False
        shutil.copy(self.constants.sequoia_apfs_driver_path, self.constants.drivers_path)
        support.BuildSupport(self.model, self.constants, self.config).get_efi_binary_by_path(
            "apfs_aligned.efi", "UEFI", "Drivers"
        )["Enabled"] = True

        legacy_boot_driver = self.constants.drivers_path / Path("OpenLegacyBoot.efi")
        if legacy_boot_driver.exists():
            legacy_boot_driver.unlink()

    def _dual_dp_handling(self) -> None:
        """
        Dual DisplayPort 5K display chainloader for iMacPro1,1.

        Chainloads OpenCore via Apple's Hardware Diagnostics path so the display
        controller stays in dual DisplayPort 1.2 (5K) mode rather than falling back to 4K.
        """
        model_info = smbios_data.smbios_dictionary.get(self.model, {})
        if "Dual DisplayPort Display" not in model_info:
            return

        logging.info("- Adding 5K Dual DisplayPort chainloader (diags.efi)")
        self.config["Misc"]["Boot"]["LauncherPath"] = "\\boot.efi"

        diag_dir = self.constants.opencore_release_folder / Path("System/Library/CoreServices/.diagnostics/Drivers/HardwareDrivers")
        diag_dir.mkdir(parents=True, exist_ok=True)
        if self.constants.boot_efi is True:
            path_oc_loader = self.constants.opencore_release_folder / Path("EFI/BOOT/BOOTx64.efi")
        else:
            path_oc_loader = self.constants.opencore_release_folder / Path("System/Library/CoreServices/boot.efi")
        shutil.move(path_oc_loader, diag_dir / Path("Product.efi"))
        shutil.copy(self.constants.diags_launcher_path, self.constants.opencore_release_folder)
        shutil.move(
            self.constants.opencore_release_folder / Path("diags.efi"),
            self.constants.opencore_release_folder / Path("boot.efi"),
        )

    def _hardware_options_handling(self) -> None:
        """
        Apply optional T2 hardware quirks configured in Settings.
        """
        model_info = smbios_data.smbios_dictionary.get(self.model, {})

        if self.constants.dGPU_switch is True and "Switchable GPUs" in model_info:
            logging.info("- Allowing GMUX switching in Windows (SignalAppleOS)")
            self.config["Booter"]["Quirks"]["SignalAppleOS"] = True

        if self.constants.apfs_trim_timeout is False:
            logging.info("- Disabling APFS Trim timeout")
            self.config["Kernel"]["Quirks"]["SetApfsTrimTimeout"] = 0

        if self.constants.disable_connectdrivers is True:
            logging.info("- Disabling ConnectDrivers")
            self.config["UEFI"]["ConnectDrivers"] = False

        if self.constants.nvram_write is False:
            logging.info("- Disabling Hardware NVRAM Write")
            self.config["NVRAM"]["WriteFlash"] = False
