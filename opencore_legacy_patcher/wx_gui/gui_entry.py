"""
gui_entry.py: Entry point for the wxPython GUI.
"""

import wx
import sys
import atexit
import logging

from Cocoa import NSApp, NSApplication

from .. import constants
from ..support import global_settings
from ..wx_gui import gui_main_menu


class SupportedEntryPoints:
    MAIN_MENU  = "home"
    BUILD_OC   = "build"
    INSTALL_OC = "install_oc"
    T2_TOOLS   = "t2_tools"
    UPDATE_APP = "update"


class EntryPoint:

    def __init__(self, global_constants: constants.Constants) -> None:
        self.app: wx.App = None
        self.frame: wx.Frame = None
        self.constants: constants.Constants = global_constants
        self.constants.gui_mode = True
        self._cleaned_up: bool = False

    def _generate_base_data(self) -> None:
        self.app = wx.App()
        self.app.SetAppName(self.constants.patcher_name)

        NSApplication.sharedApplication()
        NSApp().activateIgnoringOtherApps_(True)

    def start(self, entry: str = SupportedEntryPoints.MAIN_MENU) -> None:
        """
        Launch the wxPython GUI at the specified entry point.
        """
        if "--reset_first_launch" in sys.argv:
            global_settings.GlobalEnviromentSettings().delete_property("FirstLaunchWelcomeShown")

        self._generate_base_data()

        logging.info(f"Entry point set: {entry}")
        self.constants.gui_mode = True

        nightly = " (Nightly)" if not (self.constants.commit_info[0] or "").startswith("refs/tags") else ""
        self.frame = gui_main_menu.MainFrame(
            None,
            title=f"{self.constants.patcher_name} {self.constants.patcher_version}{nightly}",
            global_constants=self.constants,
            initial_view=entry,
        )

        atexit.register(self.OnCloseFrame)
        try:
            self.app.MainLoop()
        finally:
            self.OnCloseFrame()
            router = getattr(self.constants, "_payload_router", None)
            if router is not None and hasattr(router, "unmount"):
                router.unmount()

    def OnCloseFrame(self, event: wx.Event = None) -> None:
        """
        Close the wxPython GUI cleanly without pumping queued CallAfter callbacks during shutdown.
        """
        if self._cleaned_up or not self.frame:
            return
        self._cleaned_up = True

        logging.info("Cleaning up wxPython GUI")
        frame = self.frame
        self.frame = None
        try:
            frame._closing = True
            if bool(frame) and not frame.IsBeingDeleted():
                frame.SetTransparent(0)
                frame.DestroyChildren()
                frame.Destroy()
        except RuntimeError:
            pass
        if self.app:
            try:
                self.app.ExitMainLoop()
            except RuntimeError:
                pass
