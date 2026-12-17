"""
defaults.py: Generate default OpenCore build settings for Tahoe-dropped Apple T2 Macs.
"""

import logging
import plistlib

from pathlib import Path

from .. import constants
from . import global_settings, utilities


class GenerateDefaults:

    def __init__(
        self,
        model: str,
        host_is_target: bool,
        global_constants: constants.Constants,
        ignore_settings_file: bool = False,
    ) -> None:
        self.constants: constants.Constants = global_constants
        self.model: str = model
        self.host_is_target: bool = host_is_target
        self.ignore_settings_file: bool = ignore_settings_file

        # Reset T2 build defaults
        self.constants.verbose_debug = False
        self.constants.opencore_debug = False
        self.constants.kext_debug = False
        self.constants.kext_variant = "RELEASE"
        self.constants.showpicker = True
        self.constants.oc_timeout = 5
        self.constants.vault = False
        self.constants.nvram_write = True
        self.constants.dGPU_switch = False
        self.constants.disable_connectdrivers = False
        self.constants.apfs_trim_timeout = True

        self.constants.recovery_status = utilities.check_recovery()

        if self.host_is_target:
            for gpu in self.constants.computer.gpus:
                if gpu.device_id_unspoofed == -1:
                    gpu.device_id_unspoofed = gpu.device_id
                if gpu.vendor_id_unspoofed == -1:
                    gpu.vendor_id_unspoofed = gpu.vendor_id

            if "-v" in (utilities.get_nvram("boot-args") or ""):
                self.constants.verbose_debug = True

        self._load_gui_defaults()

    def _load_gui_defaults(self) -> None:
        """
        Load persisted GUI settings from global settings plist when building for the local host.
        """
        if not self.host_is_target or self.ignore_settings_file:
            return

        settings_plist = global_settings.GlobalEnviromentSettings().global_settings_plist
        if not Path(settings_plist).exists():
            return

        try:
            with Path(settings_plist).open("rb") as handle:
                plist = plistlib.load(handle)
        except Exception as exc:
            logging.error("Error: Unable to read global settings file")
            logging.error(exc)
            return

        for key, value in plist.items():
            if not key.startswith("GUI:"):
                continue

            constants_key = key.removeprefix("GUI:")
            if value == "PYTHON_NONE_VALUE":
                value = None

            if not hasattr(self.constants, constants_key):
                continue

            original_type = type(getattr(self.constants, constants_key))
            new_type = type(value)
            if original_type != new_type:
                logging.error(f"Global settings type mismatch for {constants_key}: {original_type} vs {new_type}")
                logging.error(f"Removing {key} from global settings")
                global_settings.GlobalEnviromentSettings().delete_property(key)
                continue

            logging.info(f"Setting {constants_key} to {value}")
            setattr(self.constants, constants_key, value)

        self.constants.kext_variant = "DEBUG" if self.constants.kext_debug else "RELEASE"
