"""
arguments.py: CLI argument handling
"""

import sys
import time
import logging
import plistlib
import threading
import subprocess

from pathlib import Path

from . import subprocess_wrapper

from .. import constants

from ..efi_builder import build
from ..sys_patch import sys_patch

from ..datasets import (
    model_array,
    os_data
)

from . import (
    utilities,
    defaults,
    t2_preflight,
    t2_wifi_firmware,
    validation
)



# Generic building args
class arguments:

    def __init__(self, global_constants: constants.Constants, parsed_args=None) -> None:
        self.constants: constants.Constants = global_constants

        self.args = parsed_args if parsed_args is not None else utilities.check_cli_args()

        self._parse_arguments()


    def _configure_ocpbp_context(self) -> None:
        """
        Apply optional --model / --offline_assets_dir / /Volumes/OCPBP auto-discovery
        for OCPBP and offline patching commands.
        """
        from ..ocpbp import esp_sync

        if getattr(self.args, "offline_assets_dir", None):
            try:
                discovered = esp_sync.discover_offline_assets_dir(
                    explicit_dir=self.args.offline_assets_dir,
                    global_constants=self.constants,
                )
                self.constants.offline_assets_dir = discovered
            except FileNotFoundError as exc:
                logging.error(str(exc))
                sys.exit(1)
        elif self.constants.offline_assets_dir is None:
            discovered = esp_sync.discover_offline_assets_dir(
                explicit_dir=None,
                global_constants=self.constants,
            )
            if discovered is not None:
                self.constants.offline_assets_dir = discovered

        if getattr(self.args, "model", None) and not self.args.build:
            requested_model = self.args.model
            if not utilities.is_t2_mac(requested_model):
                logging.error(utilities.t2_only_unsupported_message(requested_model))
                sys.exit(1)
            if (
                requested_model not in model_array.SupportedSMBIOS
                and not getattr(self.args, "support_all", False)
                and not self.constants.allow_oc_everywhere
            ):
                logging.error(f"Native T2 model {requested_model} requires --support_all to override.")
                sys.exit(1)
            self.constants.custom_model = requested_model
            defaults.GenerateDefaults(
                requested_model,
                False,
                self.constants,
                ignore_settings_file=True,
            )

        if getattr(self.args, "target_vol", None):
            self.constants.target_vol = self.args.target_vol
        elif getattr(self.args, "unpatch_target_vol", None):
            self.constants.target_vol = self.args.unpatch_target_vol


    def _parse_arguments(self) -> None:
        """
        Parses arguments passed to the patcher
        """

        if self.args is None:
            self._ocpbp_tui_handler()
            return

        if self.args.validate:
            self._validation_handler()
            return

        if (
            self.args.ocpbp
            or self.args.target_vol
            or self.args.unpatch_target_vol
            or self.args.sync_esp
            or self.args.offline_assets_dir
        ):
            self._configure_ocpbp_context()

        if self.args.ocpbp:
            self._ocpbp_tui_handler()
            return

        if self.args.target_vol:
            self._target_patch_handler()
            if self.args.sync_esp:
                self._sync_esp_handler()
            return

        if self.args.unpatch_target_vol:
            self._target_unpatch_handler()
            if self.args.sync_esp:
                self._sync_esp_handler()
            return

        if self.args.sync_esp:
            self._sync_esp_handler()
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

        if self.args.patch_sys_vol:
            self._sys_patch_handler()
            return

        if self.args.unpatch_sys_vol:
            self._sys_unpatch_handler()
            return

        if self.args.prepare_for_update:
            self._prepare_for_update_handler()
            return

        if self.args.cache_os:
            self._cache_os_handler()
            return

        if self.args.auto_patch:
            self._sys_patch_auto_handler()
            return


    def _validation_handler(self) -> None:
        """
        Enter validation mode
        """
        logging.info("Set Validation Mode")
        validation.PatcherValidation(self.constants)


    def _ocpbp_tui_handler(self) -> None:
        """
        Launch interactive Recovery Terminal UI without GUI dependencies
        """
        from ..ocpbp import tui

        assets_dir = getattr(self.args, "offline_assets_dir", None) if self.args else None
        ui = tui.OCPBPTerminalUI(self.constants, offline_assets_dir=assets_dir)
        exit_code = ui.run()
        if exit_code:
            sys.exit(exit_code)


    @staticmethod
    def _prompt_clear_pending_update(pending_info: sys_patch.PendingUpdateInfo) -> bool:
        """
        Prompt CLI user to clear a pending macOS update blocking root patching
        """
        print(f"\n[Pending Update] {pending_info.summary()}")
        try:
            answer = input("Clear the pending update so root patching can continue? [y/N]: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False
        return answer in ("y", "yes")


    def _target_patch_handler(self) -> None:
        """
        Start offline root volume patching for --target_vol
        """
        target_vol = self.args.target_vol
        model = self.constants.custom_model or self.constants.computer.real_model
        if not utilities.is_t2_mac(model, self.constants):
            logging.error(utilities.t2_only_unsupported_message(model))
            sys.exit(1)
        interactive_tty = bool(sys.stdin is not None and sys.stdin.isatty())
        interactive = bool(getattr(self.args, "interactive_unlock", False) or interactive_tty)
        logging.info(f"Starting offline OCPBP target volume patching for: {target_vol}")
        patcher = sys_patch.PatchSysVolume(
            model,
            self.constants,
            None,
            target_vol=target_vol,
            offline_assets_dir=self.constants.offline_assets_dir,
            passphrase=getattr(self.args, "passphrase", None),
            interactive_unlock=interactive,
            pending_update_prompt=self._prompt_clear_pending_update if interactive_tty else None,
        )
        patcher.start_patch()
        if patcher.patch_set_dictionary != {} and not self.constants.root_patcher_succeeded:
            logging.error(f"Offline root volume patching failed for target: {target_vol}")
            sys.exit(1)


    def _target_unpatch_handler(self) -> None:
        """
        Start offline root volume unpatching for --unpatch_target_vol
        """
        target_vol = self.args.unpatch_target_vol
        model = self.constants.custom_model or self.constants.computer.real_model
        if not utilities.is_t2_mac(model, self.constants):
            logging.error(utilities.t2_only_unsupported_message(model))
            sys.exit(1)
        interactive = bool(
            getattr(self.args, "interactive_unlock", False)
            or (sys.stdin is not None and sys.stdin.isatty())
        )
        logging.info(f"Starting offline OCPBP target volume unpatching for: {target_vol}")
        patcher = sys_patch.PatchSysVolume(
            model,
            self.constants,
            None,
            target_vol=target_vol,
            offline_assets_dir=self.constants.offline_assets_dir,
            passphrase=getattr(self.args, "passphrase", None),
            interactive_unlock=interactive,
        )
        patcher.start_unpatch()
        if not self.constants.root_patcher_succeeded:
            logging.error(f"Offline root volume unpatching failed for target: {target_vol}")
            sys.exit(1)


    def _sync_esp_handler(self) -> None:
        """
        Rebuild and install root-patch-ready OpenCore onto an internal ESP
        """
        from ..ocpbp import esp_sync
        from ..sys_patch.mount import mount

        target_group = None
        target_ref = getattr(self.args, "target_vol", None) or getattr(self.args, "unpatch_target_vol", None)
        if target_ref:
            try:
                target_group = mount.APFSVolumeResolver().resolve_target(target_ref)
            except Exception as exc:
                logging.warning(f"Could not resolve target group for ESP prioritization: {exc}")

        manager = esp_sync.ESPSyncManager(self.constants)
        result = manager.sync_internal_esp(
            esp_partition=getattr(self.args, "esp_disk", None),
            target_group=target_group,
            model=self.constants.custom_model,
            mode="rebuild",
        )
        logging.info(f"Internal ESP sync completed: {result}")


    def _t2_preflight_handler(self) -> None:
        """
        Run read-only Apple T2 pre-flight diagnostics against the live host.
        """
        host_model = self.constants.computer.real_model
        if not utilities.is_t2_mac(host_model, self.constants):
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


    def _sys_patch_handler(self) -> None:
        """
        Start root volume patching
        """
        model = self.constants.custom_model or self.constants.computer.real_model
        if not utilities.is_t2_mac(model, self.constants):
            logging.error(utilities.t2_only_unsupported_message(model))
            sys.exit(1)

        logging.info("Set System Volume patching")
        if "Library/InstallerSandboxes/" in str(self.constants.payload_path):
            logging.info("- Running from Installer Sandbox, blocking OS updaters")
            thread = threading.Thread(target=sys_patch.PatchSysVolume(model, self.constants, None).start_patch)
            thread.start()
            while thread.is_alive():
                utilities.block_os_updaters()
                time.sleep(1)
        else:
            interactive_tty = bool(sys.stdin is not None and sys.stdin.isatty())
            sys_patch.PatchSysVolume(
                model,
                self.constants,
                None,
                pending_update_prompt=self._prompt_clear_pending_update if interactive_tty else None,
            ).start_patch()


    def _sys_unpatch_handler(self) -> None:
        """
        Start root volume unpatching
        """
        model = self.constants.custom_model or self.constants.computer.real_model
        if not utilities.is_t2_mac(model, self.constants):
            logging.error(utilities.t2_only_unsupported_message(model))
            sys.exit(1)
        logging.info("Set System Volume unpatching")
        sys_patch.PatchSysVolume(model, self.constants, None).start_unpatch()


    def _sys_patch_auto_handler(self) -> None:
        """
        Start root volume auto patching
        """
        model = self.constants.custom_model or self.constants.computer.real_model
        if not utilities.is_t2_mac(model, self.constants):
            logging.error(utilities.t2_only_unsupported_message(model))
            sys.exit(1)

        logging.info("Set Auto patching")
        from ..sys_patch.auto_patcher.start import StartAutomaticPatching
        StartAutomaticPatching(self.constants).start_auto_patch()


    def _prepare_for_update_handler(self) -> None:
        """
        Prepare host for macOS update
        """
        logging.info("Preparing host for macOS update")

        os_data = utilities.fetch_staged_update(variant="Update")
        if os_data[0] is None:
            logging.info("No update staged, skipping")
            return

        os_version = os_data[0]
        os_build   = os_data[1]

        logging.info(f"Preparing for update to {os_version} ({os_build})")

        self._clean_le_handler()


    def _cache_os_handler(self) -> None:
        """
        Fetch KDK for incoming OS
        """
        results = subprocess.run(["/bin/ps", "-ax"], stdout=subprocess.PIPE)
        if results.stdout.decode("utf-8").count("OpenCore-Patcher --cache_os") > 1:
            logging.info("Another instance of OS caching is running, exiting")
            return

        from ..wx_gui import gui_entry
        gui_entry.EntryPoint(self.constants).start(entry=gui_entry.SupportedEntryPoints.OS_CACHE)


    def _clean_le_handler(self) -> None:
        """
        Clean /Library/Extensions of problematic kexts
        Note macOS Ventura and older do this automatically
        """

        if self.constants.detected_os < os_data.os_data.sonoma:
            return

        logging.info("Cleaning /Library/Extensions")

        for kext in Path("/Library/Extensions").glob("*.kext"):
            if not Path(f"{kext}/Contents/Info.plist").exists():
                continue
            try:
                kext_plist = plistlib.load(open(f"{kext}/Contents/Info.plist", "rb"))
            except Exception as e:
                logging.info(f"  - Failed to load plist for {kext.name}: {e}")
                continue
            if "GPUCompanionBundles" not in kext_plist:
                continue
            logging.info(f"  - Removing {kext.name}")
            subprocess_wrapper.run_as_root(["/bin/rm", "-rf", kext])


    def _build_handler(self) -> None:
        """
        Start config building process
        """
        logging.info("Set OpenCore Build")

        allow_native = bool(self.args.support_all or self.constants.allow_oc_everywhere)
        if self.args.model:
            target_model = self.args.model
            if not utilities.is_t2_mac(target_model):
                logging.error(utilities.t2_only_unsupported_message(target_model))
                sys.exit(1)
            if target_model not in model_array.SupportedSMBIOS and not allow_native:
                logging.error(
                    f"Model '{target_model}' natively supports macOS Tahoe. "
                    "Pass --support_all to build an OpenCore config for a natively supported T2 Mac."
                )
                sys.exit(1)
            logging.info(f"- Using custom model: {target_model}")
            self.constants.custom_model = target_model
            defaults.GenerateDefaults(target_model, False, self.constants)
        else:
            target_model = self.constants.computer.real_model
            if not utilities.is_t2_mac(target_model, self.constants):
                logging.error(
                    f"{utilities.t2_only_unsupported_message(target_model)}\n"
                    "To build an OpenCore EFI for an external T2 Mac from this host, pass --model <T2Model>."
                )
                sys.exit(1)
            if target_model not in model_array.SupportedSMBIOS and not allow_native:
                logging.error(
                    f"Your T2 Mac ({target_model}) natively supports macOS Tahoe. "
                    "Pass --support_all to build for a native T2 Mac, or --model <T2Model> for a dropped T2 Mac."
                )
                sys.exit(1)
            logging.info(f"- Using detected model: {target_model}")
            defaults.GenerateDefaults(target_model, True, self.constants)

        if self.args.verbose:
            logging.info("- Set verbose configuration")
            self.constants.verbose_debug = True
        else:
            self.constants.verbose_debug = False  # Override Defaults detected

        if self.args.debug_oc:
            logging.info("- Set OpenCore DEBUG configuration")
            self.constants.opencore_debug = True

        if self.args.debug_kext:
            logging.info("- Set kext DEBUG configuration")
            self.constants.kext_debug = True

        if self.args.hide_picker:
            logging.info("- Set HidePicker configuration")
            self.constants.showpicker = False

        if self.args.disable_sip:
            logging.info("- Set Disable SIP configuration")
            self.constants.sip_status = False
        else:
            self.constants.sip_status = True  # Override Defaults detected

        target_model = self.constants.custom_model or self.constants.computer.real_model
        if self.args.disable_smb or utilities.is_t2_mac(target_model, self.constants):
            logging.info("- Set Disable SecureBootModel configuration")
            self.constants.secure_status = False
        else:
            self.constants.secure_status = True  # Override Defaults detected

        if self.args.vault:
            logging.info("- Set Vault configuration")
            self.constants.vault = True

        if self.args.firewire:
            logging.info("- Set FireWire Boot configuration")
            self.constants.firewire_boot = True

        if self.args.nvme:
            logging.info("- Set NVMe Boot configuration")
            self.constants.nvme_boot = True

        if self.args.wlan:
            logging.info("- Set Wake on WLAN configuration")
            self.constants.enable_wake_on_wlan = True

        if self.args.disable_tb:
            logging.info("- Set Disable Thunderbolt configuration")
            self.constants.disable_tb = True

        if self.args.force_surplus:
            logging.info("- Forcing SurPlus override configuration")
            self.constants.force_surplus = True

        if self.args.moderate_smbios:
            logging.info("- Set Moderate SMBIOS Patching configuration")
            self.constants.serial_settings = "Moderate"

        if self.args.smbios_spoof:
            if self.args.smbios_spoof == "Minimal":
                self.constants.serial_settings = "Minimal"
            elif self.args.smbios_spoof == "Moderate":
                self.constants.serial_settings = "Moderate"
            elif self.args.smbios_spoof == "Advanced":
                self.constants.serial_settings = "Advanced"
            else:
                logging.info(f"- Unknown SMBIOS arg passed: {self.args.smbios_spoof}")

        if getattr(self.args, "t2_installer_workaround", False):
            logging.info("- Set T2 Installer Workaround configuration")
            self.constants.t2_installer_workaround = True

        if self.args.support_all:
            logging.info("- Building for natively supported model")
            self.constants.allow_oc_everywhere = True
            self.constants.serial_settings = "None"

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
