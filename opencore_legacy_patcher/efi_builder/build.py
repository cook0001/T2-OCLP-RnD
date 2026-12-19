"""
build.py: Generates OpenCore EFI configurations tailored for Tahoe-dropped Apple T2 Macs.
"""

import copy
import pickle
import shutil
import logging
import struct
import zipfile
import plistlib

from pathlib import Path
from datetime import date

from .. import constants
from ..support import utilities

from .networking import wireless
from . import (
    firmware,
    support,
    security,
    misc
)


# Clean-room 32-byte BridgeVersion.bin floor payload (8 x little-endian uint32):
# header 0x00000101, major 15, minor 16, build 0, followed by 16 zero bytes.
# On T2 Macs, a fresh BridgeOSBootSessionUUID (forced power-off, battery/AC loss,
# or SMC reset) leaves SEP SKS (EP 7) gated until Apple UEFI MacBoot (#[MB:C])
# commits a BridgeVersion.bin next to the launched EFI binary. Using 15.16.0.0
# stays below every shipping T2 bridgeOS build, so it works across all T2 models
# and cross-host builds without tripping AppleFailedBootPolicy.
T2_BRIDGE_VERSION_BIN: bytes = struct.pack("<IIIIIIII", 0x00000101, 15, 16, 0, 0, 0, 0, 0)


def rmtree_handler(func, path, exc_info) -> None:
    if exc_info[0] == FileNotFoundError:
        return
    raise  # pylint: disable=misplaced-bare-raise


class BuildOpenCore:
    """
    Core build library for generating and validating OpenCore EFI configurations
    strictly targeting Tahoe-dropped Apple T2 Intel Macs.
    """

    def __init__(self, model: str, global_constants: constants.Constants) -> None:
        self.model: str = model
        self.config: dict = None
        self.constants: constants.Constants = global_constants

        self._build_opencore()

    def _build_efi(self) -> None:
        """
        Build OpenCore EFI directory and config.plist.
        """
        if not utilities.is_unsupported_t2_mac(self.model):
            raise ValueError(utilities.t2_only_unsupported_message(self.model))

        utilities.cls()
        logging.info(f"Building Configuration {'for external' if self.constants.custom_model else 'on model'}: {self.model}")

        self._generate_base()
        self._set_revision()

        # Enable Lilu and preserve Apple T2 hardware invariants:
        # native SMBIOS/DataHub pass-through, intact AppleVTD IOMMU for SEPM/BCE/Audio/ANS2 DMA,
        # and T2-safe Booter quirks.
        support.BuildSupport(self.model, self.constants, self.config).enable_kext(
            "Lilu.kext", self.constants.lilu_version, self.constants.lilu_path
        )
        self.config["Kernel"]["Quirks"]["DisableLinkeditJettison"] = True

        self.config["Booter"]["Quirks"]["ProtectSecureBoot"] = True
        # Do not shim Mac EFI hibernation wake on T2 Macs: LauncherPath=Default
        # hashes \EFI\OC\OpenCore.efi rather than the 24 KB boot.efi bootstrap
        # shim, and T2 hibernation wake is disabled below.
        self.config["Booter"]["Quirks"]["ForceBooterSignature"] = False
        self.config["Kernel"]["Quirks"]["DisableIoMapper"] = False
        self.config["Kernel"]["Quirks"]["DisableIoMapperMapping"] = False
        self.config["Kernel"]["Quirks"]["PanicNoKextDump"] = True
        self.config["Kernel"]["Quirks"]["CustomSMBIOSGuid"] = False
        self.config["PlatformInfo"]["Automatic"] = False
        self.config["PlatformInfo"]["UpdateSMBIOS"] = False
        self.config["PlatformInfo"]["UpdateDataHub"] = False
        self.config["PlatformInfo"]["UpdateNVRAM"] = False
        self.config["UEFI"]["ProtocolOverrides"]["DataHub"] = False
        # Real Mac EFI manages hibernation itself; with HibernateMode=Auto,
        # OpenCore's OcActivateHibernateWake synthesizes volatile boot-signature
        # and boot-image-key from RTC even after SMC HBKP is cleared, pushing
        # Tahoe boot.efi CheckHibernate into broken dehibernation.
        self.config["Misc"]["Boot"]["HibernateMode"] = "None"
        self.config["Misc"]["Boot"]["HibernateSkipsPicker"] = False

        # Enable Lilu plugins on macOS Tahoe
        self.config["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["boot-args"] += " -lilubetaall"

        for builder_cls in (
            firmware.BuildFirmware,
            wireless.BuildWirelessNetworking,
            security.BuildSecurity,
            misc.BuildMiscellaneous,
        ):
            builder_cls(self.model, self.constants, self.config)

        self._write_t2_bridge_version()

        if self.constants.validate is False:
            logging.info("- Adding bootmgfw.efi BlessOverride")
            self.config["Misc"]["BlessOverride"] += ["\\EFI\\Microsoft\\Boot\\bootmgfw.efi"]

    def _generate_base(self) -> None:
        """
        Extract base OpenCore archive and copy config.plist template.
        """
        if not Path(self.constants.build_path).exists():
            logging.info("Creating build folder")
            Path(self.constants.build_path).mkdir()
        else:
            logging.info("Build folder already present, skipping")

        if Path(self.constants.opencore_zip_copied).exists():
            logging.info("Deleting old copy of OpenCore zip")
            Path(self.constants.opencore_zip_copied).unlink()
        if Path(self.constants.opencore_release_folder).exists():
            logging.info("Deleting old copy of OpenCore folder")
            shutil.rmtree(self.constants.opencore_release_folder, onerror=rmtree_handler, ignore_errors=True)

        logging.info("")
        logging.info(f"- Adding OpenCore v{self.constants.opencore_version} {'DEBUG' if self.constants.opencore_debug is True else 'RELEASE'}")
        shutil.copy(self.constants.opencore_zip_source, self.constants.build_path)
        zipfile.ZipFile(self.constants.opencore_zip_copied).extractall(self.constants.build_path)

        logging.info("- Adding config.plist for OpenCore")
        shutil.copy(self.constants.plist_template, self.constants.oc_folder)
        with Path(self.constants.plist_path).open("rb") as handle:
            self.config = plistlib.load(handle)

    def _write_t2_bridge_version(self) -> None:
        """
        Write a deterministic 32-byte 15.16.0.0 BridgeVersion.bin next to every
        EFI entry binary staged for a T2 target.
        """
        release_dir = Path(self.constants.opencore_release_folder)
        targets = [
            release_dir / "System" / "Library" / "CoreServices" / "BridgeVersion.bin",
            release_dir / "EFI" / "OC" / "BridgeVersion.bin",
        ]
        # Dual DisplayPort iMacPro1,1 stages diags.efi at ESP root \boot.efi.
        if (release_dir / "boot.efi").exists():
            targets.append(release_dir / "BridgeVersion.bin")

        logging.info("- Adding T2 BridgeVersion.bin (15.16.0.0 floor)")
        for target in targets:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(T2_BRIDGE_VERSION_BIN)

    def _set_revision(self) -> None:
        """
        Populate revision metadata in config.plist and OpenCore NVRAM.
        """
        self.config["#Revision"]["Build-Version"] = f"{self.constants.patcher_version} - {date.today()}"
        if not self.constants.custom_model:
            self.config["#Revision"]["Build-Type"] = "OpenCore Built on Target Machine"
            computer_copy = copy.copy(self.constants.computer)
            computer_copy.ioregistry = None
            self.config["#Revision"]["Hardware-Probe"] = pickle.dumps(computer_copy)
        else:
            self.config["#Revision"]["Build-Type"] = "OpenCore Built for External Machine"
        self.config["#Revision"]["OpenCore-Version"] = f"{self.constants.opencore_version} - {'DEBUG' if self.constants.opencore_debug is True else 'RELEASE'}"
        self.config["#Revision"]["Original-Model"] = self.model
        self.config["#Revision"]["Spoofed-Model"] = f"{self.model} - None"
        self.config["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"]["OCLP-Version"] = f"{self.constants.patcher_version}"
        self.config["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"]["OCLP-Model"] = self.model

    def _save_config(self) -> None:
        """
        Write config.plist to disk.
        """
        with Path(self.constants.plist_path).open("wb") as handle:
            plistlib.dump(self.config, handle, sort_keys=True)

    def _build_opencore(self) -> None:
        """
        Generate, clean, optionally vault, and validate the OpenCore EFI bundle.
        """
        self._build_efi()
        support.BuildSupport(self.model, self.constants, self.config).cleanup()
        self._save_config()

        support.BuildSupport(self.model, self.constants, self.config).sign_files()
        support.BuildSupport(self.model, self.constants, self.config).validate_pathing()

        logging.info("")
        logging.info(f"Your OpenCore EFI for {self.model} has been built at:")
        logging.info(f"    {self.constants.opencore_release_folder}")
        logging.info("")
