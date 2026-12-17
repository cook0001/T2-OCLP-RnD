"""
support.py: Utility class for OpenCore EFI build steps.
"""

import shutil
import typing
import logging
import plistlib
import zipfile
import subprocess

from pathlib import Path

from .. import constants


class BuildSupport:
    """
    Support helpers for build.py and EFI builder modules.
    """

    def __init__(self, model: str, global_constants: constants.Constants, config: dict) -> None:
        self.model: str = model
        self.config: dict = config
        self.constants: constants.Constants = global_constants

    @staticmethod
    def get_item_by_kv(iterable: list, key: str, value: typing.Any) -> dict:
        item = None
        for i in iterable:
            if i[key] == value:
                item = i
                break
        return item

    def get_kext_by_bundle_path(self, bundle_path: str) -> dict:
        kext: dict = self.get_item_by_kv(self.config["Kernel"]["Add"], "BundlePath", bundle_path)
        if not kext:
            logging.info(f"- Could not find kext {bundle_path}!")
            raise IndexError
        return kext

    def get_efi_binary_by_path(self, bundle_name: str, entry_type: str, efi_type: str) -> dict:
        efi_binary: dict = self.get_item_by_kv(self.config[entry_type][efi_type], "Path", bundle_name)
        if not efi_binary:
            logging.info(f"- Could not find {efi_type}: {bundle_name}!")
            raise IndexError
        return efi_binary

    def enable_kext(self, kext_name: str, kext_version: str, kext_path: Path, check: bool = False) -> None:
        kext: dict = self.get_kext_by_bundle_path(kext_name)

        if callable(check) and not check():
            return

        if kext["Enabled"] is True:
            return

        logging.info(f"- Adding {kext_name} {kext_version}")
        shutil.copy(kext_path, self.constants.kexts_path)
        kext["Enabled"] = True

    def enable_t2tahoefixup(self) -> None:
        """
        Enable T2TahoeFixup.kext (Darwin 25 / macOS Tahoe+) from the bundled release archive.
        """
        self.enable_kext(
            "T2TahoeFixup.kext",
            self.constants.t2tahoefixup_version,
            self.constants.t2tahoefixup_path,
        )

    def enable_t2_wifi_kexts(self) -> None:
        """
        Enable SSV-safe T2 Broadcom Wi-Fi companion kexts (T2WLANInjector + T2WLANHashstore)
        with MinKernel=25.0.0 from payloads/Kexts/T2/.
        """
        self.enable_kext(
            "T2WLANInjector.kext",
            self.constants.t2wlan_injector_version,
            self.constants.t2wlan_injector_path,
        )
        self.enable_kext(
            "T2WLANHashstore.kext",
            self.constants.t2wlan_hashstore_version,
            self.constants.t2wlan_hashstore_path,
        )

    def sign_files(self) -> None:
        """
        Sign OpenCore EFI files for Vault mode.
        """
        if self.constants.vault is False:
            return

        logging.info("- Vaulting EFI\n=========================================")
        popen = subprocess.Popen(
            [str(self.constants.vault_path), f"{self.constants.oc_folder}/"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
        )
        for stdout_line in iter(popen.stdout.readline, ""):
            logging.info(stdout_line.strip())
        logging.info("=========================================")

    def validate_pathing(self) -> None:
        """
        Validate that every ACPI table, kext, tool, and driver in config.plist exists on disk
        and no unreferenced drivers or tools remain.
        """
        logging.info("- Validating generated config")
        config_file = Path(self.constants.opencore_release_folder / Path("EFI/OC/config.plist"))
        if not config_file.exists():
            logging.info("- OpenCore config file missing!!!")
            raise Exception("OpenCore config file missing")

        with config_file.open("rb") as handle:
            config_plist = plistlib.load(handle)

        for acpi in config_plist["ACPI"]["Add"]:
            if not Path(self.constants.opencore_release_folder / Path("EFI/OC/ACPI") / Path(acpi["Path"])).exists():
                logging.info(f"- Missing ACPI Table: {acpi['Path']}")
                raise Exception(f"Missing ACPI Table: {acpi['Path']}")

        for kext in config_plist["Kernel"]["Add"]:
            kext_path = Path(self.constants.opencore_release_folder / Path("EFI/OC/Kexts") / Path(kext["BundlePath"]))
            kext_binary_path = Path(kext_path / Path(kext["ExecutablePath"]))
            kext_plist_path = Path(kext_path / Path(kext["PlistPath"]))
            if not kext_path.exists():
                logging.info(f"- Missing kext: {kext_path}")
                raise Exception(f"Missing {kext_path}")
            if not kext_binary_path.exists():
                logging.info(f"- Missing {kext['BundlePath']}'s binary: {kext_binary_path}")
                raise Exception(f"Missing {kext_binary_path}")
            if not kext_plist_path.exists():
                logging.info(f"- Missing {kext['BundlePath']}'s plist: {kext_plist_path}")
                raise Exception(f"Missing {kext_plist_path}")

        for tool in config_plist["Misc"]["Tools"]:
            if not Path(self.constants.opencore_release_folder / Path("EFI/OC/Tools") / Path(tool["Path"])).exists():
                logging.info(f"- Missing tool: {tool['Path']}")
                raise Exception(f"Missing tool: {tool['Path']}")

        for driver in config_plist["UEFI"]["Drivers"]:
            if not Path(self.constants.opencore_release_folder / Path("EFI/OC/Drivers") / Path(driver["Path"])).exists():
                logging.info(f"- Missing driver: {driver['Path']}")
                raise Exception(f"Missing driver: {driver['Path']}")

        for tool_files in Path(self.constants.opencore_release_folder / Path("EFI/OC/Tools")).glob("*"):
            if tool_files.name not in [x["Path"] for x in config_plist["Misc"]["Tools"]]:
                logging.info(f"- Missing tool from config: {tool_files.name}")
                raise Exception(f"Missing tool from config: {tool_files.name}")

        for driver_file in Path(self.constants.opencore_release_folder / Path("EFI/OC/Drivers")).glob("*"):
            if driver_file.name not in [x["Path"] for x in config_plist["UEFI"]["Drivers"]]:
                logging.info(f"- Found extra driver: {driver_file.name}")
                raise Exception(f"Found extra driver: {driver_file.name}")

        self._validate_malformed_kexts(self.constants.opencore_release_folder / Path("EFI/OC/Kexts"))

    def _validate_malformed_kexts(self, directory: str | Path) -> None:
        """
        Validate Info.plist and executable paths for extracted kexts.
        """
        for kext_folder in Path(directory).glob("*.kext"):
            info_plist = Path(kext_folder / Path("Contents/Info.plist"))
            if not info_plist.exists():
                continue

            with info_plist.open("rb") as handle:
                kext_data = plistlib.load(handle)
            if "CFBundleExecutable" in kext_data:
                expected_executable = Path(kext_folder / Path("Contents/MacOS") / Path(kext_data["CFBundleExecutable"]))
                if not expected_executable.exists():
                    logging.info(f"- Missing executable for {kext_folder.name}: Contents/MacOS/{expected_executable.name}")
                    raise Exception(f" - Missing executable for {kext_folder.name}: Contents/MacOS/{expected_executable.name}")

            if Path(kext_folder / Path("Contents/PlugIns")).exists():
                self._validate_malformed_kexts(kext_folder / Path("Contents/PlugIns"))

    def cleanup(self) -> None:
        """
        Strip disabled config entries, extract bundled zips, and drop debug symbol bundles.
        """
        logging.info("- Cleaning up files")
        entries_to_clean = {
            "ACPI":   ["Add", "Delete", "Patch"],
            "Booter": ["Patch"],
            "Kernel": ["Add", "Block", "Force", "Patch"],
            "Misc":   ["Tools"],
            "UEFI":   ["Drivers"],
        }

        for entry, sub_entries in entries_to_clean.items():
            for sub_entry in sub_entries:
                for item in list(self.config[entry][sub_entry]):
                    if item["Enabled"] is False:
                        self.config[entry][sub_entry].remove(item)

        for kext in self.constants.kexts_path.rglob("*.zip"):
            with zipfile.ZipFile(kext) as zip_file:
                zip_file.extractall(self.constants.kexts_path)
            kext.unlink()

        for item in self.constants.oc_folder.rglob("*.zip"):
            with zipfile.ZipFile(item) as zip_file:
                zip_file.extractall(self.constants.oc_folder)
            item.unlink()

        for dsym in list(self.constants.kexts_path.glob("*.dSYM")):
            if dsym.is_dir():
                shutil.rmtree(dsym)
            elif dsym.exists():
                dsym.unlink()

        if not self.constants.recovery_status:
            for macosx_dir in self.constants.build_path.rglob("__MACOSX"):
                shutil.rmtree(macosx_dir)

        for kext in Path(self.constants.opencore_release_folder / Path("EFI/OC/Kexts")).glob("*.kext"):
            for plugin in Path(kext / "Contents/PlugIns/").glob("*.kext"):
                if not any(enabled["BundlePath"].endswith(plugin.name) for enabled in self.config["Kernel"]["Add"]):
                    raise Exception(f" - Unknown plugin found: {plugin.name}")

        Path(self.constants.opencore_zip_copied).unlink()
