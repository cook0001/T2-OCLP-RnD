"""
gui_build.py: In-window UI for building OpenCore EFI for Tahoe-dropped Apple T2 Macs.
"""

import wx
import time
import logging
import threading
import traceback

from .. import constants
from ..efi_builder import build
from ..support import t2_preflight, t2_wifi_firmware, utilities
from ..wx_gui import gui_support, gui_strings


class BuildPanel(wx.Panel):
    """
    Renders OpenCore build logs and post-build actions inside the main window.
    """

    def __init__(self, parent: wx.Window, app, global_constants: constants.Constants) -> None:
        super().__init__(parent)
        logging.info("Initializing Build Panel")
        self.app = app
        self.constants = global_constants
        self.build_successful = False

        model = self.constants.custom_model or self.constants.computer.real_model
        self.log_panel = gui_support.LogOutputPanel(
            self,
            title=gui_strings.BUILD["title"],
            subtitle=f"Model: {model}",
            primary_label=gui_strings.BUILD["install_button"],
            on_primary=lambda: self.app.navigate("install_oc"),
            on_back=self.app.go_home,
        )

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(self.log_panel, 1, wx.EXPAND)
        self.SetSizer(sizer)

        if self.constants.update_stage != gui_support.AutoUpdateStages.INACTIVE:
            self.constants.update_stage = gui_support.AutoUpdateStages.BUILDING

    def _offer_wifi_staging_if_needed(self, target_model: str) -> tuple[bool, bool]:
        """
        On local builds for a dropped-Wi-Fi T2 Mac whose donor firmware is not yet staged,
        offer SSV-safe Wi-Fi staging right before building.

        Returns (should_continue_build, handled_wifi_prompt).
        """
        if self.constants.custom_model or self.constants.validate:
            return True, False

        verified_wifi = t2_wifi_firmware.get_verified_host_wifi_spec(self.constants.computer)
        if verified_wifi is None or verified_wifi[0] != target_model:
            return True, False

        if t2_wifi_firmware.is_firmware_staged(target_model):
            return True, False

        _, chip, subdir = verified_wifi
        dlg = wx.MessageDialog(
            self.app,
            gui_strings.BUILD["wifi_stage_msg"].format(model=target_model, chip=chip, subdir=subdir),
            gui_strings.BUILD["wifi_stage_title"],
            wx.YES_NO | wx.CANCEL | wx.ICON_WARNING,
        )
        dlg.SetYesNoCancelLabels(
            gui_strings.BUILD["wifi_stage_now"],
            gui_strings.BUILD["wifi_build_anyway"],
            gui_strings.NAV["cancel"],
        )
        try:
            choice = dlg.ShowModal()
        finally:
            dlg.Destroy()

        if choice == wx.ID_CANCEL:
            return False, True
        if choice == wx.ID_YES:
            gui_support.stage_t2_wifi_with_dialog(self.app, self.constants)
        return True, True

    def start(self) -> None:
        self.app.set_busy(True, "building OpenCore")
        try:
            while gui_support.PayloadMount(self.constants, self.app).is_unpack_finished() is False:
                wx.Yield()
                time.sleep(self.constants.thread_sleep_interval)

            target_model = self.constants.custom_model or self.constants.computer.real_model
            host_model = self.constants.computer.real_model
            if not utilities.is_unsupported_t2_mac(target_model):
                msg = utilities.t2_only_unsupported_message(target_model)
                logging.error(msg)
                err_dlg = wx.MessageDialog(
                    self.app,
                    f"{msg}\n\nOpen Settings to select a Tahoe-dropped Apple T2 Target Model for an external build.",
                    "Unsupported Mac Model",
                    wx.OK | wx.ICON_ERROR,
                )
                try:
                    err_dlg.ShowModal()
                finally:
                    err_dlg.Destroy()
                self.log_panel.finish(enable_primary=False)
                return

            if not self.constants.validate:
                preflight = t2_preflight.run_t2_preflight(target_model, host_model)
                if preflight.blocked:
                    summary = t2_preflight.format_preflight_summary(preflight)
                    logging.error(f"T2 pre-flight gate blocked build for {target_model}:\n{summary}")
                    err_dlg = wx.MessageDialog(
                        self.app,
                        summary,
                        "T2 Pre-Flight Check Failed",
                        wx.OK | wx.ICON_ERROR,
                    )
                    try:
                        err_dlg.ShowModal()
                    finally:
                        err_dlg.Destroy()
                    self.log_panel.finish(enable_primary=False)
                    return

                should_continue, handled_wifi = self._offer_wifi_staging_if_needed(target_model)
                if not should_continue:
                    self.log_panel.finish(enable_primary=False)
                    return

                remaining_warnings = list(preflight.warnings)
                if handled_wifi:
                    remaining_warnings = [
                        item for item in remaining_warnings
                        if "/usr/local/share/firmware/wifi/" not in item
                    ]

                if remaining_warnings:
                    filtered = t2_preflight.T2PreflightResult(
                        status="warn",
                        warnings=remaining_warnings,
                        bridge_train=preflight.bridge_train,
                    )
                    summary = t2_preflight.format_preflight_summary(filtered)
                    logging.warning(f"T2 pre-flight warnings for {target_model}:\n{summary}")
                    warn_dlg = wx.MessageDialog(
                        self.app,
                        f"{summary}\n\nContinue building OpenCore?",
                        "T2 Pre-Flight Warnings",
                        wx.YES_NO | wx.ICON_WARNING,
                    )
                    try:
                        response = warn_dlg.ShowModal()
                    finally:
                        warn_dlg.Destroy()
                    if response != wx.ID_YES:
                        self.log_panel.finish(enable_primary=False)
                        return

            thread = threading.Thread(target=self._build)
            thread.start()
            gui_support.wait_for_thread(thread)
        finally:
            self.app.set_busy(False)

        self.log_panel.finish(enable_primary=self.build_successful)

        if self.build_successful is False:
            err_dlg = wx.MessageDialog(
                self.app,
                gui_strings.BUILD["error_msg"],
                gui_strings.BUILD["error_title"],
                wx.OK | wx.ICON_ERROR,
            )
            try:
                err_dlg.ShowModal()
            finally:
                err_dlg.Destroy()
            return

        dlg = wx.MessageDialog(
            self.app,
            gui_strings.BUILD["done_msg"],
            gui_strings.BUILD["done_title"],
            wx.YES_NO | wx.ICON_QUESTION,
        )
        dlg.SetYesNoLabels(gui_strings.BUILD["install_now"], gui_strings.BUILD["view_log"])
        try:
            choice = dlg.ShowModal()
        finally:
            dlg.Destroy()
        if choice == wx.ID_YES:
            wx.CallAfter(self.app.navigate, "install_oc")

    def _build(self) -> None:
        with gui_support.capture_logs(self.log_panel.text_box):
            try:
                target_model = self.constants.custom_model or self.constants.computer.real_model
                build.BuildOpenCore(target_model, self.constants)
                self.build_successful = True
            except Exception:
                logging.error("An internal error occurred while building:\n")
                logging.error(traceback.format_exc())
                if "TypeError: unsupported type: <class 'NoneType'>" in traceback.format_exc():
                    logging.error("If you continue to see this error, reset settings or delete:")
                    logging.error("Path: /Users/Shared/.com.dortania.opencore-legacy-patcher.plist")
