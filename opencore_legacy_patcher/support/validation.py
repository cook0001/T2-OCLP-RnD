"""
validation.py: OpenCore EFI build and ocvalidate suite for Tahoe-dropped Apple T2 Macs.
"""

import logging
import subprocess

from .. import constants
from ..datasets import example_data, model_array
from ..efi_builder import build
from . import subprocess_wrapper


class PatcherValidation:
    """
    Validates OpenCore EFI builds against ocvalidate for every supported Tahoe-dropped T2 Mac
    and sample hardware dump across default and flipped T2 option sets.
    """

    def __init__(self, global_constants: constants.Constants) -> None:
        self.constants: constants.Constants = global_constants
        self.constants.validate = True

        self.valid_dumps = [
            example_data.iMacPro.iMacPro11_Stock,
            example_data.MacBookAir.MacBookAir81_Stock,
            example_data.MacBookAir.MacBookAir91_Stock,
            example_data.MacBookPro.MacBookPro151_Stock,
            example_data.MacBookPro.MacBookPro152_Stock,
            example_data.Macmini.Macmini81_Stock,
        ]

        self._validate_configs()

    def _run_ocvalidate(self, label: str) -> None:
        result = subprocess.run(
            [self.constants.ocvalidate_path, f"{self.constants.opencore_release_folder}/EFI/OC/config.plist"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        if result.returncode != 0:
            logging.info("Error on build!")
            subprocess_wrapper.log(result)
            raise Exception(f"Validation failed for {label}")
        logging.info(f"Validation succeeded for {label}")

    def _build_prebuilt(self) -> None:
        for model in model_array.SupportedSMBIOS:
            logging.info(f"Validating predefined model: {model}")
            self.constants.custom_model = model
            build.BuildOpenCore(self.constants.custom_model, self.constants)
            self._run_ocvalidate(f"predefined model: {model}")

    def _build_dumps(self) -> None:
        for dump in self.valid_dumps:
            self.constants.computer = dump
            self.constants.custom_model = ""
            logging.info(f"Validating dumped model: {self.constants.computer.real_model}")
            build.BuildOpenCore(self.constants.computer.real_model, self.constants)
            self._run_ocvalidate(f"dumped model: {self.constants.computer.real_model}")

    def _validate_configs(self) -> None:
        try:
            # First pass: stock T2 defaults
            self.constants.verbose_debug = False
            self.constants.opencore_debug = False
            self.constants.kext_debug = False
            self.constants.kext_variant = "RELEASE"
            self.constants.showpicker = True
            self.constants.oc_timeout = 5
            self.constants.nvram_write = True
            self.constants.dGPU_switch = False
            self.constants.disable_connectdrivers = False
            self.constants.apfs_trim_timeout = True
            self._build_prebuilt()
            self._build_dumps()

            # Second pass: flipped T2 options
            self.constants.verbose_debug = True
            self.constants.opencore_debug = True
            self.constants.kext_debug = True
            self.constants.kext_variant = "DEBUG"
            self.constants.showpicker = False
            self.constants.oc_timeout = 10
            self.constants.nvram_write = False
            self.constants.dGPU_switch = True
            self.constants.disable_connectdrivers = True
            self.constants.apfs_trim_timeout = False
            self._build_prebuilt()
            self._build_dumps()
        finally:
            subprocess.run(["/bin/rm", "-rf", self.constants.build_path], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
