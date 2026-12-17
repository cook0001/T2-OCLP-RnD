"""
gui_t2_tools.py: In-window T2 Pre-Flight & SSV-Safe Wi-Fi staging panel.
"""

import wx
import logging
import threading

from pathlib import Path

from .. import constants
from ..datasets import model_array
from ..support import t2_preflight, t2_wifi_firmware, utilities
from ..wx_gui import gui_strings, gui_support


class T2ToolsPanel(wx.Panel):
    """
    Displays live Apple T2 pre-flight status (including SIP and APFS SSV seal status)
    and provides SSV-safe donor Wi-Fi firmware staging for dropped-Wi-Fi T2 Macs.
    """

    def __init__(self, parent: wx.Window, app, global_constants: constants.Constants) -> None:
        super().__init__(parent)
        logging.info("Initializing T2 Pre-Flight & Wi-Fi Panel")
        self.app = app
        self.constants = global_constants
        self.active_step: wx.Panel = None
        self._state: t2_preflight.T2HostState = None
        self._result: t2_preflight.T2PreflightResult = None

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
        self.refresh_status()

    def refresh_status(self) -> None:
        host_model = self.constants.computer.real_model
        if not utilities.is_unsupported_t2_mac(host_model):
            self._show_non_dropped_host_view(host_model)
            return

        self._set_step(
            gui_support.IndeterminateProgressPanel(
                self,
                self.constants,
                gui_strings.T2_TOOLS["title"],
                message=gui_strings.T2_TOOLS["fetching"],
                on_back=self.app.go_home,
            )
        )

        self._state = None
        self._result = None

        def _probe() -> None:
            self._state = t2_preflight.probe_t2_host_state(host_model)
            self._result = t2_preflight.evaluate_t2_preflight(self._state, host_model)

        thread = threading.Thread(target=_probe, daemon=True)
        thread.start()
        gui_support.wait_for_thread(thread)
        self._show_t2_status_view()

    def _show_non_dropped_host_view(self, host_model: str) -> None:
        step = wx.Panel(self)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(
            gui_support.PageHeader(
                step,
                gui_strings.T2_TOOLS["title"],
                subtitle=f"Host: {host_model}",
                back_label=gui_strings.NAV["return_main"],
                on_back=self.app.go_home,
            ),
            0,
            wx.EXPAND,
        )

        supported = ", ".join(model_array.T2TahoeDroppedMacs)
        if host_model in model_array.T2NativeTahoeMacs:
            headline = f"{host_model} natively supports macOS Tahoe."
            body = (
                f"{host_model} is natively supported by macOS Tahoe and does not require "
                f"OpenCore Legacy Patcher T2.\n\n"
                f"To build an OpenCore EFI or USB installer for a Tahoe-dropped Apple T2 Mac "
                f"from this machine, open Settings and choose a Target Model.\n\n"
                f"Supported Tahoe-dropped T2 Macs:\n{supported}"
            )
        else:
            headline = "Live T2 checks run directly on a Tahoe-dropped Apple T2 Mac."
            body = (
                f"This host ({host_model}) is not one of the 10 Tahoe-dropped Apple T2 Macs.\n\n"
                f"You can still build an external OpenCore EFI and macOS installer USB from this Mac "
                f"by opening Settings and selecting one of the supported Target Models:\n{supported}\n\n"
                f"SSV-safe Wi-Fi firmware staging (BCM4355 for MacBookAir8,1/8,2; BCM4377b for "
                f"MacBookAir9,1, MacBookPro15,4, MacBookPro16,3) runs directly on the target T2 Mac "
                f"so hardware verification can match the installed Broadcom card."
            )

        status_lbl = wx.StaticText(step, label=headline)
        status_lbl.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_BOLD))
        outer.Add(status_lbl, 0, wx.LEFT | wx.RIGHT | wx.TOP, 16)

        report_box = wx.TextCtrl(step, value=body, style=wx.TE_READONLY | wx.TE_MULTILINE | wx.TE_RICH2)
        report_box.SetFont(gui_support.font_factory(12, wx.FONTWEIGHT_NORMAL))
        outer.Add(report_box, 1, wx.EXPAND | wx.ALL, 16)

        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        settings_btn = wx.Button(step, label="Open Settings", size=(140, 30))
        settings_btn.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
        settings_btn.Bind(wx.EVT_BUTTON, lambda evt: self.app.navigate("settings"))
        btn_row.Add(settings_btn, 0, wx.RIGHT, 10)

        ret_btn = wx.Button(step, label=gui_strings.NAV["return_main"], size=(170, 30))
        ret_btn.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
        ret_btn.Bind(wx.EVT_BUTTON, lambda evt: self.app.go_home())
        btn_row.Add(ret_btn, 0)

        outer.Add(btn_row, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.BOTTOM, 16)
        step.SetSizer(outer)
        self._set_step(step)

    def _show_t2_status_view(self) -> None:
        host_model = self.constants.computer.real_model
        state = self._state
        result = self._result
        report = t2_preflight.format_preflight_report(state, result)

        if result.blocked:
            headline = "Pre-Flight Status: Action Required"
        elif result.warnings:
            headline = "Pre-Flight Status: Ready with Warnings"
        else:
            headline = "Pre-Flight Status: Passed"

        verified_wifi = t2_wifi_firmware.get_verified_host_wifi_spec(self.constants.computer)
        wifi_spec = t2_wifi_firmware.get_model_wifi_spec(host_model)

        step = wx.Panel(self)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(
            gui_support.PageHeader(
                step,
                gui_strings.T2_TOOLS["title"],
                subtitle=f"Host: {host_model} • {headline}",
                back_label=gui_strings.NAV["return_main"],
                on_back=self.app.go_home,
            ),
            0,
            wx.EXPAND,
        )

        if wifi_spec is None:
            wifi_note_text = gui_strings.T2_TOOLS["native_wifi_note"]
        elif state.t2_wifi_firmware_staged:
            wifi_note_text = gui_strings.T2_TOOLS["dropped_wifi_staged_note"].format(
                chip=wifi_spec[0], subdir=wifi_spec[1]
            )
        else:
            wifi_note_text = gui_strings.T2_TOOLS["dropped_wifi_missing_note"].format(
                chip=wifi_spec[0], subdir=wifi_spec[1]
            )

        wifi_note = wx.StaticText(step, label=wifi_note_text)
        wifi_note.SetFont(gui_support.font_factory(11, wx.FONTWEIGHT_NORMAL))
        wifi_note.SetForegroundColour(wx.Colour(128, 128, 128))
        wifi_note.Wrap(600)
        outer.Add(wifi_note, 0, wx.LEFT | wx.RIGHT | wx.TOP, 16)

        report_box = wx.TextCtrl(step, value=report, style=wx.TE_READONLY | wx.TE_MULTILINE | wx.TE_RICH2)
        report_box.SetFont(gui_support.monospace_font_factory(11, wx.FONTWEIGHT_NORMAL))
        outer.Add(report_box, 1, wx.EXPAND | wx.ALL, 16)

        btn_row = wx.BoxSizer(wx.HORIZONTAL)

        stage_label = (
            gui_strings.T2_TOOLS["stage_local_btn"].format(chip=verified_wifi[1])
            if verified_wifi is not None
            else gui_strings.T2_TOOLS["stage_default_btn"]
        )
        stage_btn = wx.Button(step, label=stage_label, size=(190, 30))
        stage_btn.SetFont(gui_support.font_factory(12, wx.FONTWEIGHT_NORMAL))
        stage_btn.Enable(verified_wifi is not None)
        stage_btn.Bind(wx.EVT_BUTTON, self._on_stage_local)
        btn_row.Add(stage_btn, 0, wx.RIGHT, 8)

        stage_ext_btn = wx.Button(step, label=gui_strings.T2_TOOLS["stage_external_btn"], size=(175, 30))
        stage_ext_btn.SetFont(gui_support.font_factory(12, wx.FONTWEIGHT_NORMAL))
        stage_ext_btn.Enable(verified_wifi is not None)
        stage_ext_btn.Bind(wx.EVT_BUTTON, self._on_stage_external)
        btn_row.Add(stage_ext_btn, 0, wx.RIGHT, 8)

        refresh_btn = wx.Button(step, label=gui_strings.T2_TOOLS["refresh_btn"], size=(115, 30))
        refresh_btn.SetFont(gui_support.font_factory(12, wx.FONTWEIGHT_NORMAL))
        refresh_btn.Bind(wx.EVT_BUTTON, lambda evt: self.refresh_status())
        btn_row.Add(refresh_btn, 0, wx.RIGHT, 8)

        ret_btn = wx.Button(step, label=gui_strings.NAV["return_main"], size=(155, 30))
        ret_btn.SetFont(gui_support.font_factory(12, wx.FONTWEIGHT_NORMAL))
        ret_btn.Bind(wx.EVT_BUTTON, lambda evt: self.app.go_home())
        btn_row.Add(ret_btn, 0)

        outer.Add(btn_row, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.LEFT | wx.RIGHT | wx.BOTTOM, 16)
        step.SetSizer(outer)
        self._set_step(step)

    def _on_stage_local(self, event: wx.Event = None) -> None:
        if gui_support.stage_t2_wifi_with_dialog(self.app, self.constants, target_root=Path("/")):
            self.refresh_status()

    def _on_stage_external(self, event: wx.Event = None) -> None:
        with wx.DirDialog(
            self.app,
            gui_strings.T2_TOOLS["select_target_vol"],
            defaultPath="/Volumes",
            style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST,
        ) as dlg:
            if dlg.ShowModal() != wx.ID_OK:
                return
            target_root = Path(dlg.GetPath())

        if gui_support.stage_t2_wifi_with_dialog(self.app, self.constants, target_root=target_root):
            self.refresh_status()
