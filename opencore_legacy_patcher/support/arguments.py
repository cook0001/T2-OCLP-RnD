"""
arguments.py: CLI argument handling for OpenCore Legacy Patcher T2.
"""

import sys
import logging

from pathlib import Path

from .. import constants
from ..efi_builder import build
from . import (
    defaults,
    t2_preflight,
    t2_wifi_firmware,
    utilities,
    validation,
)


class arguments:

    def __init__(self, global_constants: constants.Constants, parsed_args=None) -> None:
        self.constants: constants.Constants = global_constants
        self.args = parsed_args if parsed_args is not None else utilities.check_cli_args()
        self._parse_arguments()

    def _parse_arguments(self) -> None:
        if self.args is None:
            return

        if self.args.validate:
            self._validation_handler()
            return

        if getattr(self.args, "t2_preflight", False):
            self._t2_preflight_handler()
            return

        if getattr(self.args, "stage_t2_wifi", False):
            self._stage_t2_wifi_handler()
            return

        if self.args.build:
            self._build_handler()
            return

    def _validation_handler(self) -> None:
        logging.info("Set Validation Mode")
        validation.PatcherValidation(self.constants)

    def _t2_preflight_handler(self) -> None:
        """
        Run read-only Apple T2 pre-flight diagnostics against the live host.
        """
        host_model = self.constants.computer.real_model
        if not utilities.is_unsupported_t2_mac(host_model):
            logging.error(utilities.t2_only_unsupported_message(host_model))
            sys.exit(1)
        state = t2_preflight.probe_t2_host_state(host_model)
        result = t2_preflight.evaluate_t2_preflight(state, host_model)
        report = t2_preflight.format_preflight_report(state, result)
        for line in report.splitlines():
            logging.info(line)
        if result.blocked:
            sys.exit(1)

    def _stage_t2_wifi_handler(self) -> None:
        """
        Stage cryptographically verified local pre-Tahoe donor Wi-Fi firmware for a dropped T2 Mac
        into <target>/usr/local/share/firmware/wifi/<subdir>/ without touching the sealed SSV.
        """
        model = self.args.model or self.constants.custom_model or self.constants.computer.real_model
        source = Path(self.args.t2_wifi_source) if getattr(self.args, "t2_wifi_source", None) else None
        target = Path(self.args.t2_wifi_target) if getattr(self.args, "t2_wifi_target", None) else Path("/")
        logging.info(f"Staging SSV-safe T2 Wi-Fi firmware for {model} (target={target})")
        ok, message = t2_wifi_firmware.stage_firmware(
            model,
            self.constants.computer,
            explicit_source=source,
            target_root=target,
        )
        if ok:
            logging.info(f"- {message}")
        else:
            logging.error(f"- {message}")
            sys.exit(1)

    def _build_handler(self) -> None:
        """
        Build an OpenCore EFI strictly targeting a Tahoe-dropped Apple T2 Mac.
        """
        logging.info("Set OpenCore Build")

        if self.args.model:
            target_model = self.args.model
            if not utilities.is_unsupported_t2_mac(target_model):
                logging.error(utilities.t2_only_unsupported_message(target_model))
                sys.exit(1)
            logging.info(f"- Using custom model: {target_model}")
            self.constants.custom_model = target_model
            defaults.GenerateDefaults(target_model, False, self.constants)
        else:
            target_model = self.constants.computer.real_model
            if not utilities.is_unsupported_t2_mac(target_model):
                logging.error(
                    f"{utilities.t2_only_unsupported_message(target_model)}\n"
                    "To build an OpenCore EFI for a Tahoe-dropped T2 Mac from this host, pass --model <T2Model>."
                )
                sys.exit(1)
            logging.info(f"- Using detected model: {target_model}")
            defaults.GenerateDefaults(target_model, True, self.constants)

        if self.args.verbose:
            logging.info("- Set verbose configuration")
            self.constants.verbose_debug = True
        else:
            self.constants.verbose_debug = False

        if self.args.debug_oc:
            logging.info("- Set OpenCore DEBUG configuration")
            self.constants.opencore_debug = True

        if self.args.debug_kext:
            logging.info("- Set kext DEBUG configuration")
            self.constants.kext_debug = True
            self.constants.kext_variant = "DEBUG"

        if self.args.hide_picker:
            logging.info("- Set HidePicker configuration")
            self.constants.showpicker = False

        if self.args.vault:
            logging.info("- Set Vault configuration")
            self.constants.vault = True

        final_model = self.constants.custom_model or self.constants.computer.real_model
        if not self.constants.validate and not self.constants.custom_model:
            preflight = t2_preflight.run_t2_preflight(final_model, self.constants.computer.real_model)
            if preflight.blocked:
                summary = t2_preflight.format_preflight_summary(preflight)
                logging.error(f"T2 pre-flight gate blocked build for {final_model}:\n{summary}")
                sys.exit(1)
            if preflight.warnings:
                summary = t2_preflight.format_preflight_summary(preflight)
                logging.warning(f"T2 pre-flight warnings for {final_model}:\n{summary}")

        build.BuildOpenCore(final_model, self.constants)
