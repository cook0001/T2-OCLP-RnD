"""
gui_support.py: Utilities for interacting with the wxPython GUI.
"""

import wx
import sys
import logging
import threading
import subprocess
import applescript
import contextlib

from pathlib import Path

from . import gui_about, gui_strings

from .. import constants
from ..datasets import os_data
from ..support import utilities


def get_font_face():
    if not get_font_face.font_face:
        get_font_face.font_face = wx.SystemSettings.GetFont(wx.SYS_DEFAULT_GUI_FONT).GetFaceName() or "Lucida Grande"
    return get_font_face.font_face


get_font_face.font_face = None


def font_factory(size: int, weight):
    return wx.Font(size, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, weight, False, get_font_face())


def monospace_font_factory(size: int, weight=None):
    w = wx.FONTWEIGHT_NORMAL if weight is None else weight
    return wx.Font(size, wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, w, False)


class AutoUpdateStages:
    INACTIVE = 0
    CHECKING = 1
    BUILDING = 2
    INSTALLING = 3
    FINISHED = 4


class GenerateMenubar:

    def __init__(self, frame: wx.Frame, global_constants: constants.Constants) -> None:
        self.frame: wx.Frame = frame
        self.constants: constants.Constants = global_constants

    def generate(self) -> wx.MenuBar:
        menubar = wx.MenuBar()
        fileMenu = wx.Menu()

        aboutItem = fileMenu.Append(wx.ID_ABOUT, f"&About {gui_strings.APP_NAME}")
        prefsItem = fileMenu.Append(wx.ID_PREFERENCES, gui_strings.MAIN_MENU["settings_menu"])
        checkUpdatesItem = fileMenu.Append(wx.ID_ANY, gui_strings.MAIN_MENU["check_updates_menu"])
        fileMenu.AppendSeparator()
        revealLogItem = fileMenu.Append(wx.ID_ANY, gui_strings.MAIN_MENU["reveal_log_menu"])
        exitItem = fileMenu.Append(wx.ID_EXIT, gui_strings.MAIN_MENU["quit_menu"])

        menubar.Append(fileMenu, "&File")
        self.frame.SetMenuBar(menubar)

        self.frame.Bind(wx.EVT_MENU, lambda event: gui_about.AboutFrame(self.constants), aboutItem)
        self.frame.Bind(
            wx.EVT_MENU,
            lambda event: self.frame.open_settings() if hasattr(self.frame, "open_settings") else None,
            prefsItem,
        )
        self.frame.Bind(
            wx.EVT_MENU,
            lambda event: self.frame.check_for_updates_manual() if hasattr(self.frame, "check_for_updates_manual") else None,
            checkUpdatesItem,
        )
        self.frame.Bind(
            wx.EVT_MENU,
            lambda event: subprocess.run(["/usr/bin/open", "--reveal", str(self.constants.log_filepath)]) if self.constants.log_filepath else None,
            revealLogItem,
        )
        self.frame.Bind(
            wx.EVT_MENU,
            lambda event: self.frame.request_quit() if hasattr(self.frame, "request_quit") else self.frame.Close(),
            exitItem,
        )
        return menubar


class GaugePulseCallback:
    """
    Wrapper around wx.Gauge.Pulse() for indeterminate progress animations.
    """

    def __init__(self, global_constants: constants.Constants, gauge: wx.Gauge) -> None:
        self.gauge: wx.Gauge = gauge

    def start_pulse(self) -> None:
        if self.gauge:
            self.gauge.Pulse()

    def stop_pulse(self) -> None:
        pass


class CheckProperties:

    def __init__(self, global_constants: constants.Constants) -> None:
        self.constants: constants.Constants = global_constants

    def host_can_build(self) -> bool:
        """
        Return True when the effective target model is one of the 10 Tahoe-dropped Apple T2 Macs.
        """
        if self.constants.custom_model:
            return utilities.is_unsupported_t2_mac(self.constants.custom_model)
        if self.constants.host_is_hackintosh is True:
            return False
        return utilities.is_unsupported_t2_mac(self.constants.computer.real_model)

    def host_is_solarium(self) -> bool:
        if self.constants.detected_os < os_data.os_data.tahoe:
            return False
        if self.constants.commit_info[0].startswith("refs/tags"):
            return False
        return True


class PayloadMount:

    def __init__(self, global_constants: constants.Constants, frame: wx.Frame) -> None:
        self.constants: constants.Constants = global_constants
        self.frame: wx.Frame = frame

    def is_unpack_finished(self):
        if self.frame is not None:
            if getattr(self.frame, "_closing", False):
                return True
            try:
                if not bool(self.frame) or self.frame.IsBeingDeleted():
                    return True
            except RuntimeError:
                return True

        if self.constants.unpack_thread is not None and self.constants.unpack_thread.is_alive():
            return False

        if Path(self.constants.payload_kexts_path).exists():
            return True

        mount_err = getattr(self.constants, "payload_mount_error", "")
        detail = f"\n\nDetails: {mount_err}" if mount_err else ""
        popup = wx.MessageDialog(
            self.frame,
            "During unpacking of our internal files, we seemed to have encountered an error."
            f"{detail}\n\nIf you keep seeing this error, please try rebooting and redownloading the application.",
            "Internal Error occurred!",
            style=wx.OK | wx.ICON_EXCLAMATION,
        )
        popup.ShowModal()
        popup.Destroy()
        if self.frame is not None:
            try:
                self.frame.Freeze()
            except RuntimeError:
                pass
        sys.exit(1)


class ThreadHandler(logging.Handler):
    """
    Reroutes logging output to a wx.TextCtrl using safe UI callbacks.
    """

    def __init__(self, text_box: wx.TextCtrl):
        logging.Handler.__init__(self)
        self.text_box = text_box
        self._closed = False

    def close(self) -> None:
        self._closed = True
        self.text_box = None
        super().close()

    def _append_safe(self, text_box: wx.TextCtrl, text: str) -> None:
        if self._closed or text_box is None:
            return
        try:
            if not bool(text_box) or (hasattr(text_box, "IsBeingDeleted") and text_box.IsBeingDeleted()):
                return
            text_box.AppendText(text)
        except RuntimeError:
            pass

    def emit(self, record: logging.LogRecord):
        if self._closed or self.text_box is None:
            return
        target = self.text_box
        msg = self.format(record) + "\n"
        try:
            wx.CallAfter(self._append_safe, target, msg)
        except (RuntimeError, AssertionError):
            pass


DEFAULT_THREAD_SLEEP_INTERVAL: float = 0.05


def wait_for_thread(thread: threading.Thread, sleep_interval=None):
    """
    Wait for a background thread to finish while keeping UI events responsive.
    """
    interval = DEFAULT_THREAD_SLEEP_INTERVAL if sleep_interval is None else sleep_interval
    while thread.is_alive():
        wx.Yield()
        thread.join(timeout=interval)


class RestartHost:

    def __init__(self, frame: wx.Frame) -> None:
        self.frame: wx.Frame = frame

    def restart(self, event: wx.Event = None, message: str = ""):
        self.popup = wx.MessageDialog(
            self.frame,
            message,
            "Reboot to apply?",
            wx.YES_NO | wx.YES_DEFAULT | wx.ICON_INFORMATION,
        )
        self.popup.SetYesNoLabels("Reboot", "Ignore")
        try:
            answer = self.popup.ShowModal()
        finally:
            self.popup.Destroy()
        if answer == wx.ID_YES:
            self.frame.Hide()
            wx.Yield()
            try:
                applescript.AppleScript('tell app "loginwindow" to «event aevtrrst»').run()
            except applescript.ScriptError as exc:
                logging.error(f"Error while trying to reboot: {exc}")
            sys.exit(0)


@contextlib.contextmanager
def capture_logs(text_box: wx.TextCtrl):
    """
    Attach ThreadHandler to the root logger and always detach and close that exact handler.
    """
    logger = logging.getLogger()
    handler = ThreadHandler(text_box)
    logger.addHandler(handler)
    try:
        yield handler
    finally:
        logger.removeHandler(handler)
        handler.close()


class PageHeader(wx.Panel):
    """
    Standard top header bar for views inside the single-window shell.
    """

    def __init__(self, parent: wx.Window, title: str, subtitle: str = "", back_label: str = gui_strings.NAV["back"], on_back=None) -> None:
        super().__init__(parent)
        outer = wx.BoxSizer(wx.VERTICAL)
        row = wx.BoxSizer(wx.HORIZONTAL)

        self.back_button = None
        if on_back is not None:
            self.back_button = wx.Button(self, label=f"← {back_label}")
            self.back_button.SetFont(font_factory(12, wx.FONTWEIGHT_NORMAL))
            self.back_button.Bind(wx.EVT_BUTTON, lambda event: on_back())
            row.Add(self.back_button, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)

        text_col = wx.BoxSizer(wx.VERTICAL)
        self.title_label = wx.StaticText(self, label=title)
        self.title_label.SetFont(font_factory(18, wx.FONTWEIGHT_BOLD))
        text_col.Add(self.title_label, 0)

        self.subtitle_label = None
        if subtitle:
            self.subtitle_label = wx.StaticText(self, label=subtitle)
            self.subtitle_label.SetFont(font_factory(12, wx.FONTWEIGHT_NORMAL))
            self.subtitle_label.SetForegroundColour(wx.Colour(128, 128, 128))
            text_col.Add(self.subtitle_label, 0, wx.TOP, 2)

        row.Add(text_col, 1, wx.ALIGN_CENTER_VERTICAL)
        outer.Add(row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 16)
        outer.AddSpacer(10)
        outer.Add(wx.StaticLine(self), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 16)
        self.SetSizer(outer)

    def set_subtitle(self, subtitle: str) -> None:
        if self.subtitle_label is not None:
            self.subtitle_label.SetLabel(subtitle)

    def set_back_enabled(self, enabled: bool) -> None:
        if self.back_button is not None:
            self.back_button.Enable(enabled)


class IndeterminateProgressPanel(wx.Panel):
    """
    Reusable loading/progress panel supporting indeterminate pulsing and determinate % / ETA updates.
    """

    def __init__(
        self,
        parent: wx.Window,
        global_constants: constants.Constants,
        title: str,
        message: str = "",
        back_label: str = None,
        on_back=None,
        disable_back: bool = True,
    ) -> None:
        super().__init__(parent)
        self._constants = global_constants
        self._determinate = False
        sizer = wx.BoxSizer(wx.VERTICAL)
        self.header = PageHeader(self, title, back_label=back_label or gui_strings.NAV["return_main"], on_back=on_back)
        if on_back is not None and disable_back:
            self.header.set_back_enabled(False)
        sizer.Add(self.header, 0, wx.EXPAND)

        sizer.AddStretchSpacer(1)

        self.status_label = wx.StaticText(self, label=message, style=wx.ALIGN_CENTER_HORIZONTAL)
        self.status_label.SetFont(font_factory(14, wx.FONTWEIGHT_NORMAL))
        sizer.Add(self.status_label, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.LEFT | wx.RIGHT, 30)
        sizer.AddSpacer(8)

        self.detail_label = wx.StaticText(self, label="", style=wx.ALIGN_CENTER_HORIZONTAL)
        self.detail_label.SetFont(font_factory(12, wx.FONTWEIGHT_NORMAL))
        self.detail_label.SetForegroundColour(wx.Colour(128, 128, 128))
        sizer.Add(self.detail_label, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.LEFT | wx.RIGHT, 30)
        sizer.AddSpacer(12)

        self.progress_bar = wx.Gauge(self, range=1000, size=(380, 24), style=wx.GA_HORIZONTAL | wx.GA_SMOOTH)
        sizer.Add(self.progress_bar, 0, wx.ALIGN_CENTER_HORIZONTAL)

        sizer.AddStretchSpacer(2)
        self.SetSizer(sizer)

        self._pulse = GaugePulseCallback(global_constants, self.progress_bar)
        self._pulse.start_pulse()

    def set_message(self, message: str) -> None:
        try:
            if not bool(self) or self.IsBeingDeleted():
                return
            self.status_label.SetLabel(message)
            self.Layout()
        except RuntimeError:
            pass

    def set_progress(self, percent: float, detail: str = None, eta_text: str = None) -> None:
        try:
            if not bool(self) or self.IsBeingDeleted():
                return
            if percent is None or percent < 0:
                if self._determinate:
                    self._determinate = False
                    self._pulse = GaugePulseCallback(self._constants, self.progress_bar)
                    self._pulse.start_pulse()
            else:
                if not self._determinate:
                    self.stop()
                    self._determinate = True
                    self.progress_bar.SetRange(1000)
                clamped = max(0.0, min(float(percent), 100.0))
                self.progress_bar.SetValue(int(round(clamped * 10)))

            parts = []
            if percent is not None and percent >= 0:
                parts.append(f"{min(percent, 100.0):.1f}%")
            if detail:
                parts.append(detail)
            if eta_text:
                parts.append(f"ETA: {eta_text}")
            if parts:
                self.detail_label.SetLabel(" — ".join(parts))
            elif detail is not None:
                self.detail_label.SetLabel(detail)
            self.Layout()
        except RuntimeError:
            pass

    def stop(self) -> None:
        if self._pulse:
            self._pulse.stop_pulse()

    def Destroy(self) -> bool:
        self.stop()
        return super().Destroy()


class LogOutputPanel(wx.Panel):
    """
    Reusable log-streaming task view (used for Build and Install OpenCore).
    """

    def __init__(
        self,
        parent: wx.Window,
        title: str,
        subtitle: str = "",
        summary_lines: list = None,
        primary_label: str = None,
        on_primary=None,
        on_back=None,
        global_constants: constants.Constants = None,
    ) -> None:
        super().__init__(parent)
        self._constants = global_constants or getattr(parent, "constants", None)
        self._pulse = None
        sizer = wx.BoxSizer(wx.VERTICAL)

        self.header = PageHeader(self, title, subtitle=subtitle, back_label=gui_strings.NAV["return_main"], on_back=on_back)
        self.header.set_back_enabled(False)
        sizer.Add(self.header, 0, wx.EXPAND)

        if summary_lines:
            summary = wx.StaticText(self, label="\n".join(summary_lines))
            summary.SetFont(font_factory(12, wx.FONTWEIGHT_NORMAL))
            sizer.Add(summary, 0, wx.LEFT | wx.RIGHT | wx.TOP, 16)

        self.activity_bar = wx.Gauge(self, range=100, size=(-1, 10), style=wx.GA_HORIZONTAL | wx.GA_SMOOTH)
        sizer.Add(self.activity_bar, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 16)
        if self._constants is not None:
            self._pulse = GaugePulseCallback(self._constants, self.activity_bar)
            self._pulse.start_pulse()
        else:
            self.activity_bar.Pulse()

        self.text_box = wx.TextCtrl(self, value="", style=wx.TE_READONLY | wx.TE_MULTILINE | wx.TE_RICH2)
        self.text_box.SetFont(monospace_font_factory(11, wx.FONTWEIGHT_NORMAL))
        sizer.Add(self.text_box, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP | wx.BOTTOM, 16)

        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        self.copy_button = wx.Button(self, label=gui_strings.NAV["copy_log"], size=(100, 30))
        self.copy_button.SetFont(font_factory(12, wx.FONTWEIGHT_NORMAL))
        self.copy_button.Bind(wx.EVT_BUTTON, self._on_copy_log)
        btn_row.Add(self.copy_button, 0, wx.RIGHT, 8)

        self.reveal_button = None
        log_fp = getattr(self._constants, "log_filepath", None) if self._constants is not None else None
        if log_fp:
            self.reveal_button = wx.Button(self, label=gui_strings.NAV["reveal_log"], size=(105, 30))
            self.reveal_button.SetFont(font_factory(12, wx.FONTWEIGHT_NORMAL))
            self.reveal_button.Bind(wx.EVT_BUTTON, self._on_reveal_log)
            btn_row.Add(self.reveal_button, 0, wx.RIGHT, 12)

        self.primary_button = None
        if primary_label and on_primary is not None:
            self.primary_button = wx.Button(self, label=primary_label, size=(185, 30))
            self.primary_button.SetFont(font_factory(13, wx.FONTWEIGHT_NORMAL))
            self.primary_button.Bind(wx.EVT_BUTTON, lambda event: on_primary())
            self.primary_button.Disable()
            btn_row.Add(self.primary_button, 0, wx.RIGHT, 8)

        self.return_button = wx.Button(self, label=gui_strings.NAV["return_main"], size=(170, 30))
        self.return_button.SetFont(font_factory(13, wx.FONTWEIGHT_NORMAL))
        if on_back is not None:
            self.return_button.Bind(wx.EVT_BUTTON, lambda event: on_back())
        self.return_button.Disable()
        btn_row.Add(self.return_button, 0)

        sizer.Add(btn_row, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.LEFT | wx.RIGHT | wx.BOTTOM, 16)
        self.SetSizer(sizer)

    def _on_copy_log(self, event: wx.Event = None) -> None:
        try:
            content = self.text_box.GetValue()
        except RuntimeError:
            return
        clipboard = wx.Clipboard.Get()
        if clipboard.Open():
            try:
                clipboard.SetData(wx.TextDataObject(content))
            finally:
                clipboard.Close()
            self.copy_button.SetLabel(gui_strings.NAV["copied_log"])
            wx.CallLater(1500, self._reset_copy_label)

    def _reset_copy_label(self) -> None:
        try:
            if self.copy_button and not self.copy_button.IsBeingDeleted():
                self.copy_button.SetLabel(gui_strings.NAV["copy_log"])
        except RuntimeError:
            pass

    def _on_reveal_log(self, event: wx.Event = None) -> None:
        log_fp = getattr(self._constants, "log_filepath", None) if self._constants is not None else None
        if log_fp:
            subprocess.run(["/usr/bin/open", "--reveal", str(log_fp)])

    def finish(self, enable_primary: bool = False) -> None:
        if self._pulse is not None:
            self._pulse.stop_pulse()
            self._pulse = None
        try:
            if self.activity_bar and not self.activity_bar.IsBeingDeleted():
                self.activity_bar.Hide()
            self.header.set_back_enabled(True)
            self.return_button.Enable(True)
            if self.primary_button is not None:
                self.primary_button.Enable(enable_primary)
            self.Layout()
        except RuntimeError:
            pass

    def Destroy(self) -> bool:
        if self._pulse is not None:
            self._pulse.stop_pulse()
            self._pulse = None
        return super().Destroy()


def show_t2_preflight_dialog(parent: wx.Window, global_constants: constants.Constants) -> None:
    """Run read-only Apple T2 pre-flight diagnostics and show the result dialog."""
    from ..support import t2_preflight

    host_model = global_constants.computer.real_model
    if not utilities.is_unsupported_t2_mac(host_model):
        wx.MessageBox(
            utilities.t2_only_unsupported_message(host_model),
            "T2 Pre-Flight Check",
            wx.OK | wx.ICON_INFORMATION,
            parent=parent,
        )
        return

    state = t2_preflight.probe_t2_host_state(host_model)
    result = t2_preflight.evaluate_t2_preflight(state, host_model)
    report = t2_preflight.format_preflight_report(state, result)
    icon = wx.ICON_ERROR if result.blocked else (wx.ICON_WARNING if result.warnings else wx.ICON_INFORMATION)
    title = (
        "T2 Pre-Flight Check: Action Required"
        if result.blocked
        else ("T2 Pre-Flight Check: Warnings" if result.warnings else "T2 Pre-Flight Check: Passed")
    )
    wx.MessageBox(report, title, wx.OK | icon, parent=parent)


def stage_t2_wifi_with_dialog(
    parent: wx.Window,
    global_constants: constants.Constants,
    target_root: Path = Path("/"),
) -> bool:
    """Verify and stage local pre-Tahoe T2 donor Wi-Fi firmware with folder fallback."""
    from ..support import t2_wifi_firmware

    host_model = global_constants.computer.real_model
    spec = t2_wifi_firmware.get_model_wifi_spec(host_model)
    chip = spec[0] if spec is not None else "T2"
    subdir = spec[1] if spec is not None else "wifi"

    ok, message = t2_wifi_firmware.stage_firmware(
        host_model,
        global_constants.computer,
        target_root=target_root,
    )
    if not ok and "No verified local" in message:
        ask = wx.MessageBox(
            f"{message}\n\nWould you like to choose a mounted pre-Tahoe macOS volume or donor firmware folder now?",
            f"Locate Donor {chip} Firmware",
            wx.YES_NO | wx.ICON_QUESTION,
            parent=parent,
        )
        if ask == wx.YES:
            with wx.DirDialog(
                parent,
                f"Select pre-Tahoe macOS volume or {subdir} firmware folder",
                style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST,
            ) as dir_dlg:
                if dir_dlg.ShowModal() == wx.ID_OK:
                    ok, message = t2_wifi_firmware.stage_firmware(
                        host_model,
                        global_constants.computer,
                        explicit_source=Path(dir_dlg.GetPath()),
                        target_root=target_root,
                    )

    wx.MessageBox(
        message,
        "T2 Wi-Fi Firmware Staged" if ok else "T2 Wi-Fi Firmware Staging",
        wx.OK | (wx.ICON_INFORMATION if ok else wx.ICON_WARNING),
        parent=parent,
    )
    return ok
