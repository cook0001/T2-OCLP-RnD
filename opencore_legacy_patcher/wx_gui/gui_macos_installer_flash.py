"""
gui_macos_installer_flash.py: In-window macOS Installer Flash Panel (2-step flash + verify).
"""

import os
import wx
import queue
import logging
import threading
import webbrowser

from pathlib import Path

from .. import constants
from ..datasets import os_data
from ..wx_gui import gui_support, gui_strings
from ..support import (
    macos_installer_handler,
    subprocess_wrapper,
    utilities,
)


class macOSInstallerFlashPanel(wx.Panel):
    """
    In-window installer selector, USB disk/partition picker, and 2-step flash + verify pipeline.
    """

    def __init__(self, parent: wx.Window, app, global_constants: constants.Constants) -> None:
        super().__init__(parent)
        logging.info("Initializing macOS Installer Flash Panel")
        self.app = app
        self.constants = global_constants

        self.available_installers_local: dict = {}
        self.available_disks: dict = {}
        self.prepare_result: bool = False
        self.result: bool = False
        self.flash_error = None
        self.active_step: wx.Panel = None
        self.selected_target_partition: str = None
        self._installer_script_path: Path = None

        self.sizer = wx.BoxSizer(wx.VERTICAL)
        self.SetSizer(self.sizer)

    def _set_step(self, panel: wx.Panel) -> None:
        if self.active_step is not None:
            self.sizer.Detach(self.active_step)
            self.active_step.Destroy()
        self.active_step = panel
        self.sizer.Add(panel, 1, wx.EXPAND)
        self.Layout()

    def start(self) -> None:
        self._scan_installers()

    def _scan_installers(self) -> None:
        self._set_step(
            gui_support.IndeterminateProgressPanel(
                self,
                self.constants,
                gui_strings.INSTALLER["fetching_local"],
                message=gui_strings.INSTALLER["fetching_local"],
                back_label=gui_strings.NAV["back"],
                on_back=lambda: self.app.navigate("installer_choice"),
            )
        )

        def _fetch():
            self.available_installers_local = macos_installer_handler.LocalInstallerCatalog().available_apps or {}

        thread = threading.Thread(target=_fetch)
        thread.start()
        gui_support.wait_for_thread(thread)
        self._show_installer_list()

    def _show_installer_list(self) -> None:
        step = wx.Panel(self)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(
            gui_support.PageHeader(
                step,
                gui_strings.INSTALLER["select_local"],
                back_label=gui_strings.NAV["back"],
                on_back=lambda: self.app.navigate("installer_choice"),
            ),
            0,
            wx.EXPAND,
        )

        scroll = wx.ScrolledWindow(step, style=wx.VSCROLL)
        scroll.SetScrollRate(0, 16)
        list_sizer = wx.BoxSizer(wx.VERTICAL)

        if self.available_installers_local:
            logging.info("Installer(s) found:")
            entries = len(self.available_installers_local)
            for _, info in self.available_installers_local.items():
                logging.info(f"- {info['Short Name']}: {info['Version']} ({info['Build']})")
                unsupported = info["Minimum Host OS"] > self.constants.detected_os
                if unsupported:
                    min_str = os_data.os_conversion.convert_kernel_to_marketing_name(info["Minimum Host OS"])
                    app_str = f"{info['Short Name']} (Requires {min_str})"
                else:
                    app_str = f"{info['Short Name']}: {info['Version']} ({info['Build']})"

                btn = wx.Button(scroll, label=app_str, size=(420, 32))
                btn.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
                btn.Bind(wx.EVT_BUTTON, lambda event, inst=info: self.on_select(inst))
                if unsupported:
                    btn.Disable()
                elif entries == 1:
                    btn.SetDefault()
                list_sizer.Add(btn, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.BOTTOM, 8)
        else:
            empty = wx.StaticText(scroll, label=gui_strings.INSTALLER["no_local"])
            empty.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
            list_sizer.Add(empty, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP, 20)

        scroll.SetSizer(list_sizer)
        scroll.FitInside()
        outer.Add(scroll, 1, wx.EXPAND | wx.ALL, 16)

        ret_btn = wx.Button(step, label=gui_strings.NAV["return_main"], size=(170, 30))
        ret_btn.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
        ret_btn.Bind(wx.EVT_BUTTON, lambda event: self.app.go_home())
        outer.Add(ret_btn, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.BOTTOM, 16)

        step.SetSizer(outer)
        self._set_step(step)

    @staticmethod
    def _installer_xnu_major(installer: dict) -> int:
        os_major = installer.get("OS")
        if isinstance(os_major, int) and os_major > 0:
            return os_major
        build = str(installer.get("Build", ""))
        if len(build) >= 2 and build[:2].isdigit():
            return int(build[:2])
        return 0

    def on_select(self, installer: dict, skip_fusion_warning: bool = False, rescan: bool = False) -> None:
        if rescan:
            logging.info("Rescanning external disks...")
        else:
            logging.info(f"Selected installer: {installer['Short Name']} ({installer['Version']} ({installer['Build']}))")
        if (
            not skip_fusion_warning
            and not self.constants.custom_model
            and self._installer_xnu_major(installer) >= os_data.os_data.tahoe
            and utilities.detect_fusion_drive()
        ):
            logging.warning(f"Fusion Drive detected on host while selecting local installer {installer['Version']} ({installer['Build']})")
            dlg = wx.MessageDialog(
                self.app,
                gui_strings.INSTALLER["tahoe_fusion_msg"],
                gui_strings.INSTALLER["tahoe_fusion_title"],
                wx.YES_NO | wx.CANCEL | wx.ICON_WARNING,
            )
            dlg.SetYesNoCancelLabels("View GitHub Issue", "Continue", "Cancel")
            try:
                res = dlg.ShowModal()
            finally:
                dlg.Destroy()
            if res == wx.ID_CANCEL:
                return
            if res == wx.ID_YES:
                webbrowser.open("https://github.com/dortania/OpenCore-Legacy-Patcher/issues/1167")
                return

        self._set_step(
            gui_support.IndeterminateProgressPanel(
                self,
                self.constants,
                gui_strings.INSTALLER["fetching_usb"],
                message=gui_strings.INSTALLER["fetching_usb"],
                back_label=gui_strings.NAV["back"],
                on_back=self._show_installer_list,
            )
        )

        def _fetch_disks():
            self.available_disks = macos_installer_handler.InstallerCreation().list_disk_to_format() or {}
            ignore = ("disk image", "read-only", "virtual")
            for disk in list(self.available_disks.keys()):
                if any(token in self.available_disks[disk]["name"].lower() for token in ignore):
                    del self.available_disks[disk]

        thread = threading.Thread(target=_fetch_disks)
        thread.start()
        gui_support.wait_for_thread(thread)
        self._show_disk_list(installer)

    def _show_disk_list(self, installer: dict) -> None:
        step = wx.Panel(self)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(
            gui_support.PageHeader(
                step,
                gui_strings.INSTALLER["select_usb"],
                subtitle=f"Installer: {installer['Short Name']} ({installer['Version']})",
                back_label=gui_strings.NAV["back"],
                on_back=self._show_installer_list,
            ),
            0,
            wx.EXPAND,
        )

        scroll = wx.ScrolledWindow(step, style=wx.VSCROLL)
        scroll.SetScrollRate(0, 16)
        list_sizer = wx.BoxSizer(wx.VERTICAL)

        self.selected_target_partition = None

        if self.available_disks:
            logging.info("Available disks:")
            entries = len(self.available_disks)
            for disk_key, dinfo in self.available_disks.items():
                logging.info(f" - {disk_key}: {dinfo['name']} - {utilities.human_fmt(dinfo['size'])}")
                btn = wx.Button(scroll, label=f"{disk_key}: {dinfo['name']} - {utilities.human_fmt(dinfo['size'])}", size=(460, 32))
                btn.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
                btn.Bind(wx.EVT_BUTTON, lambda event, dk=disk_key, d=dinfo: self._on_pick_disk(dk, d, installer))
                if entries == 1:
                    btn.SetDefault()
                list_sizer.Add(btn, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.BOTTOM, 8)
        else:
            empty = wx.StaticText(scroll, label=gui_strings.INSTALLER["no_usb"])
            empty.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_BOLD))
            list_sizer.Add(empty, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP, 20)

        scroll.SetSizer(list_sizer)
        scroll.FitInside()
        outer.Add(scroll, 1, wx.EXPAND | wx.ALL, 16)

        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        rescan_btn = wx.Button(step, label=gui_strings.INSTALLER["rescan_usb"], size=(150, 30))
        rescan_btn.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
        rescan_btn.Bind(wx.EVT_BUTTON, lambda event: self.on_select(installer, skip_fusion_warning=True, rescan=True))
        btn_row.Add(rescan_btn, 0, wx.RIGHT, 10)

        ret_btn = wx.Button(step, label=gui_strings.NAV["return_main"], size=(170, 30))
        ret_btn.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
        ret_btn.Bind(wx.EVT_BUTTON, lambda event: self.app.go_home())
        btn_row.Add(ret_btn, 0)

        outer.Add(btn_row, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.BOTTOM, 16)
        step.SetSizer(outer)
        self._set_step(step)

    def _on_pick_disk(self, disk_key: str, disk: dict, installer: dict) -> None:
        if disk.get("partitions"):
            self._show_partition_list(disk_key, disk, installer)
            return
        self.on_select_disk(disk, installer)

    def _show_partition_list(self, disk_key: str, disk: dict, installer: dict) -> None:
        step = wx.Panel(self)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(
            gui_support.PageHeader(
                step,
                gui_strings.INSTALLER["select_target_title"].format(disk=disk_key),
                subtitle=f"{disk['name']} ({utilities.human_fmt(disk['size'])}) - {installer['Short Name']}",
                back_label=gui_strings.NAV["back"],
                on_back=lambda: self._show_disk_list(installer),
            ),
            0,
            wx.EXPAND,
        )

        erase_label = gui_strings.INSTALLER["erase_disk_btn"].format(
            disk=disk_key, size=utilities.human_fmt(disk["size"])
        )
        erase_btn = wx.Button(step, label=erase_label, size=(480, 34))
        erase_btn.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_BOLD))
        erase_btn.SetDefault()
        erase_btn.Bind(wx.EVT_BUTTON, lambda event: self.on_select_disk(disk, installer, target_partition=None))
        outer.Add(erase_btn, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP | wx.BOTTOM, 12)

        part_heading = wx.StaticText(step, label=gui_strings.INSTALLER["or_select_partition"])
        part_heading.SetFont(gui_support.font_factory(12, wx.FONTWEIGHT_NORMAL))
        part_heading.SetForegroundColour(wx.Colour(128, 128, 128))
        outer.Add(part_heading, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.BOTTOM, 6)

        scroll = wx.ScrolledWindow(step, style=wx.VSCROLL)
        scroll.SetScrollRate(0, 16)
        list_sizer = wx.BoxSizer(wx.VERTICAL)

        min_part_bytes = macos_installer_handler.compute_min_partition_bytes(installer["Path"])
        logging.info(f"Eligible GPT partitions on {disk_key} (min required: {utilities.human_fmt(min_part_bytes)}):")
        for part_key, pinfo in disk["partitions"].items():
            fs_label = pinfo.get("fs") or pinfo.get("type", "")
            fits_part = pinfo["size"] >= min_part_bytes
            logging.info(f" - {part_key}: {pinfo['name']} ({fs_label}) - {utilities.human_fmt(pinfo['size'])}")
            if fits_part:
                label = f"{part_key}: {pinfo['name']} ({fs_label}) - {utilities.human_fmt(pinfo['size'])}"
            else:
                label = (
                    f"{part_key}: {pinfo['name']} - {utilities.human_fmt(pinfo['size'])} "
                    f"(Needs {utilities.human_fmt(min_part_bytes)})"
                )
            btn = wx.Button(scroll, label=label, size=(480, 32))
            btn.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
            if fits_part:
                btn.Bind(wx.EVT_BUTTON, lambda event, p=pinfo: self.on_select_disk(disk, installer, target_partition=p))
            else:
                btn.Disable()
            list_sizer.Add(btn, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.BOTTOM, 8)

        scroll.SetSizer(list_sizer)
        scroll.FitInside()
        outer.Add(scroll, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)

        if disk.get("has_efi") is False:
            efi_note = wx.StaticText(step, label=gui_strings.INSTALLER["no_efi_note"], style=wx.ALIGN_CENTER_HORIZONTAL)
            efi_note.SetFont(gui_support.font_factory(11, wx.FONTWEIGHT_NORMAL))
            efi_note.SetForegroundColour(wx.Colour(128, 128, 128))
            outer.Add(efi_note, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        ret_btn = wx.Button(step, label=gui_strings.NAV["return_main"], size=(170, 30))
        ret_btn.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
        ret_btn.Bind(wx.EVT_BUTTON, lambda event: self.app.go_home())
        outer.Add(ret_btn, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.BOTTOM, 16)

        step.SetSizer(outer)
        self._set_step(step)

    @staticmethod
    def _read_disk_mb(root_disk: str, fallback: float = 0.0) -> float:
        try:
            return float(utilities.monitor_disk_output(root_disk))
        except Exception:
            return fallback

    def _msgbox(self, message: str, caption: str, style: int) -> int:
        parent = getattr(self, "app", None)
        if parent is not None:
            return wx.MessageBox(message, caption, style, parent=parent)
        return wx.MessageBox(message, caption, style)

    def on_select_disk(self, disk: dict, installer: dict, target_partition: dict = None) -> None:
        target_partition_node = target_partition["identifier"] if target_partition else None
        self.selected_target_partition = target_partition_node

        if target_partition is not None:
            part_label = target_partition.get("partition") or target_partition_node
            part_name = target_partition.get("name", "Untitled")
            part_size = utilities.human_fmt(target_partition["size"])
            confirm_msg = (
                f"Are you sure you want to erase partition '{part_label}' ({part_name}, {part_size}) on '{disk['name']}'?\n"
                "All data on this partition will be lost, this cannot be undone.\n\n"
                f"Other partitions on '{disk['name']}' (including EFI) will remain untouched."
            )
        else:
            confirm_msg = f"Are you sure you want to erase '{disk['name']}'?\nAll data will be lost, this cannot be undone."

        answer = self._msgbox(
            confirm_msg,
            "Confirmation",
            wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
        )
        if answer != wx.YES:
            return

        if target_partition_node:
            logging.info(f"Selected partition: {target_partition_node} on {disk['name']}")
        else:
            logging.info(f"Selected disk: {disk['name']}")

        step = wx.Panel(self)
        outer = wx.BoxSizer(wx.VERTICAL)
        header = gui_support.PageHeader(step, f"Creating Installer: {installer['Short Name']}")
        outer.Add(header, 0, wx.EXPAND)

        note1 = wx.StaticText(step, label="Creating macOS installers can take 30min+ on slower USB drives.", style=wx.ALIGN_CENTER_HORIZONTAL)
        note1.SetFont(gui_support.font_factory(11, wx.FONTWEIGHT_NORMAL))
        note1.SetForegroundColour(wx.Colour(128, 128, 128))
        outer.Add(note1, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP, 10)

        stage_label = wx.StaticText(step, label="Step 1 of 2: Preparing macOS Installer...", size=(580, -1), style=wx.ALIGN_CENTER_HORIZONTAL | wx.ST_NO_AUTORESIZE)
        stage_label.SetFont(gui_support.font_factory(14, wx.FONTWEIGHT_BOLD))
        outer.Add(stage_label, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP, 8)

        counter_label = wx.StaticText(step, label="Preparing temporary installer files...", size=(580, -1), style=wx.ALIGN_CENTER_HORIZONTAL | wx.ST_NO_AUTORESIZE)
        counter_label.SetFont(gui_support.font_factory(12, wx.FONTWEIGHT_NORMAL))
        outer.Add(counter_label, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP, 4)

        substatus_label = wx.StaticText(step, label="", size=(580, -1), style=wx.ALIGN_CENTER_HORIZONTAL | wx.ST_NO_AUTORESIZE)
        substatus_label.SetFont(gui_support.font_factory(11, wx.FONTWEIGHT_NORMAL))
        substatus_label.SetForegroundColour(wx.Colour(128, 128, 128))
        outer.Add(substatus_label, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP | wx.BOTTOM, 4)

        progress_bar = wx.Gauge(step, range=1000, size=(-1, 22), style=wx.GA_HORIZONTAL | wx.GA_SMOOTH)
        outer.Add(progress_bar, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 16)

        log_box = wx.TextCtrl(step, value="", style=wx.TE_READONLY | wx.TE_MULTILINE | wx.TE_RICH2)
        log_box.SetFont(gui_support.monospace_font_factory(11, wx.FONTWEIGHT_NORMAL))
        outer.Add(log_box, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)

        cancel_btn = wx.Button(step, label=gui_strings.INSTALLER["cancel_after_step1"], size=(210, 30))
        cancel_btn.SetFont(gui_support.font_factory(12, wx.FONTWEIGHT_NORMAL))
        outer.Add(cancel_btn, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.BOTTOM, 14)

        step.SetSizer(outer)
        self._set_step(step)

        log_queue: queue.Queue = queue.Queue()
        cancel_event = threading.Event()
        control_state = {
            "phase_step": 1,
            "cancel_after_step1": False,
        }

        def _append_log(msg: str) -> None:
            text = (msg or "").strip()
            if text:
                log_queue.put(text)

        def _drain_logs() -> None:
            lines = []
            while True:
                try:
                    lines.append(log_queue.get_nowait())
                except queue.Empty:
                    break
            if not lines:
                return
            try:
                if bool(log_box) and not log_box.IsBeingDeleted():
                    log_box.AppendText("\n".join(lines) + "\n")
            except RuntimeError:
                pass

        def _on_cancel_click(event: wx.Event) -> None:
            if control_state["phase_step"] == 1:
                if control_state["cancel_after_step1"]:
                    return
                res = self._msgbox(
                    gui_strings.INSTALLER["cancel_step1_msg"],
                    gui_strings.INSTALLER["cancel_after_step1"],
                    wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
                )
                if res == wx.YES:
                    control_state["cancel_after_step1"] = True
                    cancel_btn.SetLabel(gui_strings.INSTALLER["cancel_after_step1_pending"])
                    cancel_btn.Disable()
                    _append_log("Cancellation queued: will stop after Step 1 finishes.")
            else:
                if cancel_event.is_set():
                    return
                res = self._msgbox(
                    gui_strings.INSTALLER["cancel_step2_msg"],
                    gui_strings.NAV["cancel"],
                    wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
                )
                if res == wx.YES:
                    cancel_event.set()
                    cancel_btn.SetLabel("Cancelling...")
                    cancel_btn.Disable()
                    _append_log("Cancelling verification...")

        cancel_btn.Bind(wx.EVT_BUTTON, _on_cancel_click)

        self.app.set_busy(True, "creating macOS installer")
        utilities.disable_sleep_while_running()
        progress_bar_animation = None
        pulsing = False

        def _set_pulse(enable: bool) -> None:
            nonlocal pulsing, progress_bar_animation
            if enable and not pulsing:
                progress_bar.SetRange(100)
                progress_bar_animation = gui_support.GaugePulseCallback(self.constants, progress_bar)
                progress_bar_animation.start_pulse()
                pulsing = True
            elif not enable and pulsing:
                if progress_bar_animation is not None:
                    progress_bar_animation.stop_pulse()
                    progress_bar_animation = None
                progress_bar.SetRange(1000)
                pulsing = False

        cancelled_by_user = False

        try:
            _set_pulse(True)
            ver = installer.get("Version", "")
            ver_suffix = f" ({ver})" if ver else ""
            _append_log(f"Preparing {installer.get('Short Name', 'macOS Installer')}{ver_suffix} for {disk['name']}...")
            _drain_logs()
            if self._prepare_resources(installer["Path"], disk["identifier"], target_partition=target_partition_node) is False:
                _set_pulse(False)
                logging.error("Failed to prepare resources, cannot continue.")
                self._msgbox("Failed to prepare resources, cannot continue.", "Error", wx.OK | wx.ICON_ERROR)
                wx.CallAfter(self.app.go_home)
                return

            # Step 1 of 2: Flash macOS installer via createinstallmedia with live progress + iostat sampling
            _set_pulse(False)
            stage_label.SetLabel("Step 1 of 2: Flashing macOS Installer...")
            measured_bytes = macos_installer_handler.measure_installer_app_size(installer["Path"])
            total_installer_bytes = float(measured_bytes if measured_bytes > 0 else 16_000_000_000)
            _append_log(f"Measured installer size: {utilities.human_fmt(total_installer_bytes)}")

            root_disk = disk["identifier"].removeprefix("/dev/")
            installer_part = target_partition_node or (disk["identifier"] + "s2")
            initial_disk_mb = self._read_disk_mb(root_disk)
            self.result = False
            self.flash_error = None

            flash_state = {
                "disk_mb": initial_disk_mb,
                "phase": "Erasing and preparing USB drive...",
                "cim_pct": -1.0,
            }
            sampler_stop = threading.Event()

            def _sample_disk_io() -> None:
                while not sampler_stop.is_set():
                    flash_state["disk_mb"] = self._read_disk_mb(root_disk, flash_state["disk_mb"])
                    sampler_stop.wait(0.5)

            def _on_flash_line(line: str) -> None:
                _append_log(line)
                cim_pct, phase = utilities.parse_createinstallmedia_line(line)
                if phase:
                    flash_state["phase"] = phase
                if cim_pct is not None and cim_pct > flash_state["cim_pct"]:
                    flash_state["cim_pct"] = cim_pct

            def _flash() -> None:
                logging.info(f"Flashing {installer['Path']} to {installer_part}")
                self.result = self._flash_installer(on_line=_on_flash_line)

            sampler_thread = threading.Thread(target=_sample_disk_io, daemon=True)
            flash_thread = threading.Thread(target=_flash)
            sampler_thread.start()
            flash_thread.start()

            step1_tracker = utilities.ProgressTracker(total=total_installer_bytes, alpha=0.2, stall_threshold=8.0)
            last_counter = ""
            last_substatus = ""

            try:
                while flash_thread.is_alive():
                    _drain_logs()
                    written_bytes = max(0.0, (flash_state["disk_mb"] - initial_disk_mb) * 1_000_000.0)
                    effective_bytes = min(written_bytes, total_installer_bytes * 0.99)
                    if flash_state["cim_pct"] >= 0.0:
                        cim_bytes = (flash_state["cim_pct"] / 100.0) * total_installer_bytes
                        effective_bytes = max(effective_bytes, min(cim_bytes, total_installer_bytes * 0.99))

                    step1_tracker.update(effective_bytes)
                    pct = step1_tracker.percent()
                    speed = step1_tracker.speed()
                    eta = step1_tracker.eta_text()

                    progress_bar.SetValue(max(0, min(int(round(pct * 10)), 1000)))
                    counter_text = (
                        f"{pct:.1f}% — {utilities.human_fmt(effective_bytes)} / {utilities.human_fmt(total_installer_bytes)} "
                        f"({utilities.human_fmt(speed)}/s) — ETA: {eta}"
                    )
                    if counter_text != last_counter:
                        last_counter = counter_text
                        counter_label.SetLabel(counter_text)

                    sub_text = flash_state["phase"]
                    if step1_tracker.is_stalled():
                        sub_text = f"{sub_text} (waiting for USB write cache flush...)"
                    if sub_text != last_substatus:
                        last_substatus = sub_text
                        substatus_label.SetLabel(sub_text)

                    wx.Yield()
                    flash_thread.join(timeout=0.05)
            finally:
                sampler_stop.set()
                sampler_thread.join(timeout=1.0)
                _drain_logs()

            if self.result is False:
                logging.error("Failed to flash installer, cannot continue.")
                if self.flash_error:
                    output, error = self.flash_error
                    dlg = wx.MessageDialog(
                        self.app,
                        f"Failed to create macOS installer\n\nOutput: {output}\n\nError: {error}",
                        "Error",
                        wx.OK | wx.ICON_ERROR,
                    )
                    try:
                        dlg.ShowModal()
                    finally:
                        dlg.Destroy()
                wx.CallAfter(self.app.go_home)
                return

            progress_bar.SetValue(1000)
            counter_label.SetLabel(f"100.0% — {utilities.human_fmt(total_installer_bytes)} written")
            substatus_label.SetLabel("macOS installer flashed successfully.")
            _append_log("Step 1 complete: macOS installer flashed.")
            _drain_logs()

            mount_after_flash = utilities.grab_mount_point_from_disk(installer_part)
            if mount_after_flash:
                utilities.suppress_volume_spotlight(mount_after_flash)

            if control_state["cancel_after_step1"]:
                cancelled_by_user = True
                self._msgbox(
                    "Step 1 (flashing the macOS installer) finished, and Step 2 (integrity verification) was skipped as requested.",
                    gui_strings.INSTALLER["cancelled_title"],
                    wx.OK | wx.ICON_INFORMATION,
                )
                wx.CallAfter(self.app.go_home)
                return

            # Step 2 of 2: Validate SharedSupport.dmg integrity with live hdiutil -puppetstrings % + ETA
            control_state["phase_step"] = 2
            cancel_btn.SetLabel(gui_strings.NAV["cancel"])
            cancel_btn.Enable(True)
            stage_label.SetLabel("Step 2 of 2: Validating Installer Integrity...")
            counter_label.SetLabel("Verifying SharedSupport.dmg: 0.0% — ETA: Calculating...")
            substatus_label.SetLabel("Starting checksum verification...")
            progress_bar.SetRange(1000)
            progress_bar.SetValue(0)
            _append_log("Step 2: Verifying SharedSupport.dmg integrity...")
            _drain_logs()

            step2_tracker = utilities.ProgressTracker(total=100.0, alpha=0.25)
            val_state = {"percent": 0.0, "message": "Starting checksum verification..."}

            def _on_val_progress(pct: float) -> None:
                step2_tracker.update(pct)
                val_state["percent"] = pct

            def _on_val_message(msg: str) -> None:
                val_state["message"] = msg
                _append_log(msg)

            error_holder = {"error": "", "cancelled": False}

            def _run_validation() -> None:
                err = self._validate_installer_pkg(
                    disk["identifier"],
                    installer_partition=installer_part,
                    on_progress=_on_val_progress,
                    on_message=_on_val_message,
                    cancel_event=cancel_event,
                    use_current_thread=True,
                )
                error_holder["error"] = err
                error_holder["cancelled"] = cancel_event.is_set()

            val_thread = threading.Thread(target=_run_validation)
            val_thread.start()

            last_val_counter = ""
            last_val_msg = ""
            while val_thread.is_alive():
                _drain_logs()
                pct = val_state["percent"]
                eta = step2_tracker.eta_text()
                progress_bar.SetValue(max(0, min(int(round(pct * 10)), 1000)))
                val_text = f"Verifying SharedSupport.dmg: {pct:.1f}% — ETA: {eta}"
                if val_text != last_val_counter:
                    last_val_counter = val_text
                    counter_label.SetLabel(val_text)
                if val_state["message"] != last_val_msg:
                    last_val_msg = val_state["message"]
                    substatus_label.SetLabel(last_val_msg)
                wx.Yield()
                val_thread.join(timeout=0.05)

            _drain_logs()

            if error_holder["cancelled"] or cancel_event.is_set():
                cancelled_by_user = True
                self._msgbox(
                    gui_strings.INSTALLER["cancelled_msg"],
                    gui_strings.INSTALLER["cancelled_title"],
                    wx.OK | wx.ICON_INFORMATION,
                )
                wx.CallAfter(self.app.go_home)
                return

            error_message = error_holder["error"]
            if error_message != "":
                progress_bar.SetValue(0)
                self._msgbox(
                    f"Failed to validate installer, cannot continue.\nThis can generally happen due to a faulty USB drive.\n\n{error_message}",
                    "Corrupted Installer!",
                    wx.OK | wx.ICON_ERROR,
                )
                wx.CallAfter(self.app.go_home)
                return

            progress_bar.SetValue(1000)
            counter_label.SetLabel("100.0% — Installer verified")
            substatus_label.SetLabel("SharedSupport.dmg checksum is VALID.")
            cancel_btn.Disable()
        finally:
            _set_pulse(False)
            self.app.set_busy(False)
            utilities.enable_sleep_after_running()

        if cancelled_by_user:
            return

        if gui_support.CheckProperties(self.constants).host_can_build() is False:
            self._msgbox(
                "Installer created successfully! To install OpenCore to this USB, select a Tahoe-dropped T2 Target Model in Settings.",
                "Successfully created the macOS installer!",
                wx.OK | wx.ICON_INFORMATION,
            )
            wx.CallAfter(self.app.go_home)
            return

        answer = self._msgbox(
            "Installer created successfully! Would you like to continue and build/install OpenCore to this disk?",
            "Successfully created the macOS installer!",
            wx.YES_NO | wx.ICON_QUESTION,
        )
        if answer == wx.YES:
            wx.CallAfter(self.app.navigate, "build")
        else:
            wx.CallAfter(self.app.go_home)

    def _prepare_resources(self, installer_path: str, disk: str, target_partition: str = None) -> bool:
        script_dir = self.constants.payload_path
        if Path(script_dir).exists() and not os.access(script_dir, os.W_OK):
            script_dir = self.constants.staging_path
            script_dir.mkdir(parents=True, exist_ok=True)
        self._installer_script_path = Path(script_dir) / "Installer.sh"

        def _prep():
            self.prepare_result = macos_installer_handler.InstallerCreation().generate_installer_creation_script(
                script_dir,
                installer_path,
                disk,
                target_partition=target_partition,
            )

        thread = threading.Thread(target=_prep)
        thread.start()
        gui_support.wait_for_thread(thread)
        return self.prepare_result

    def _flash_installer(self, on_line=None) -> bool:
        logging.info("Creating macOS installer")
        script_path = getattr(self, "_installer_script_path", None) or self.constants.installer_sh_path
        with open(script_path, "r") as handle:
            logging.info(f"installer.sh contents:\n{handle.read()}")

        if on_line is not None:
            result = subprocess_wrapper.run_as_root_streaming(["/bin/sh", str(script_path)], on_line=on_line)
        else:
            result = subprocess_wrapper.run_as_root(["/bin/sh", str(script_path)], capture_output=True, text=True)
        output = result.stdout or ""
        error = result.stderr or ""

        if "Install media now available at" not in output:
            logging.info("Failed to create macOS installer")
            self.flash_error = (output, error)
            return False

        logging.info("Successfully created macOS installer")
        return True

    def _validate_installer_pkg(
        self,
        disk: str,
        installer_partition: str = None,
        on_progress=None,
        on_message=None,
        cancel_event=None,
        use_current_thread: bool = False,
    ) -> str:
        logging.info("Validating installer pkg")
        error_message = ""
        target_part = installer_partition or (disk + "s2")

        def _integrity_check():
            nonlocal error_message
            mount_point = utilities.grab_mount_point_from_disk(target_part)
            if not mount_point:
                logging.error(f"Failed to resolve mount point for {target_part}")
                error_message = f"Failed to resolve mount point for {target_part}"
                return
            dmg_path = None
            for folder in Path(mount_point).glob("*.app"):
                if folder.is_dir():
                    dmg_path = folder / "Contents" / "SharedSupport" / "SharedSupport.dmg"
                    break

            if dmg_path is None or not Path(dmg_path).exists():
                logging.error(f"Failed to find {dmg_path}")
                error_message = f"Failed to find {dmg_path}"
                return

            returncode, combined_output, cancelled = utilities.hdiutil_verify_with_progress(
                dmg_path,
                on_progress=on_progress,
                on_message=on_message,
                cancel_event=cancel_event,
            )
            if cancelled:
                return
            if returncode != 0:
                if combined_output:
                    logging.error(combined_output)
                    error_message = combined_output
                else:
                    error_message = f"hdiutil verify failed with exit code {returncode}"

        if use_current_thread:
            _integrity_check()
        else:
            thread = threading.Thread(target=_integrity_check)
            thread.start()
            gui_support.wait_for_thread(thread)

        if error_message == "" and not (cancel_event is not None and cancel_event.is_set()):
            logging.info("Installer pkg validated")
        return error_message
