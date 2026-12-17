"""
gui_settings.py: Declarative, scrollable Settings Panel for OpenCore Legacy Patcher T2.
"""

import wx
import pprint
import logging

from .. import constants
from ..wx_gui import gui_support, gui_strings
from ..support import (
    defaults,
    global_settings,
    t2_wifi_firmware,
    utilities,
)
from ..datasets import (
    model_array,
    smbios_data,
)


class SettingsPanel(wx.Panel):
    """
    Category-based scrollable Settings Panel routed inside the single main window.
    """

    _APP_ONLY_SETTINGS = frozenset({
        "IgnoreAppUpdates",
        "DisableCrashAndAnalyticsReporting",
    })

    _RESETTABLE_CONSTANTS = (
        "ignore_updates",
        "custom_model",
        "opencore_debug",
        "boot_efi",
        "showpicker",
        "nvram_write",
        "oc_timeout",
        "kext_debug",
        "kext_variant",
        "verbose_debug",
        "vault",
        "dGPU_switch",
        "disable_connectdrivers",
        "apfs_trim_timeout",
    )

    def __init__(self, parent: wx.Window, app, global_constants: constants.Constants, oc_settings_changed: bool = False) -> None:
        super().__init__(parent)
        logging.info("Initializing Settings Panel")
        self.app = app
        self.constants = global_constants
        self.oc_settings_changed = oc_settings_changed

        self.categories: list[str] = []
        self.category_pages: dict[str, wx.ScrolledWindow] = {}
        self.settings: dict = {}
        self._building_pages: bool = False

        self._build_ui()

    def _build_ui(self) -> None:
        outer = wx.BoxSizer(wx.VERTICAL)
        self.header = gui_support.PageHeader(
            self,
            gui_strings.SETTINGS["title"],
            back_label=gui_strings.NAV["return_main"],
            on_back=self.on_return,
        )
        outer.Add(self.header, 0, wx.EXPAND)

        # Target Model bar
        model_bar = wx.BoxSizer(wx.HORIZONTAL)
        model_lbl = wx.StaticText(self, label=f"{gui_strings.SETTINGS['target_model']}:")
        model_lbl.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_BOLD))
        model_bar.Add(model_lbl, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)

        self.model_choice = wx.Choice(self, choices=model_array.SupportedSMBIOS + ["Host Model"], size=(160, -1))
        self.model_choice.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
        selection = self.constants.custom_model if self.constants.custom_model else "Host Model"
        sel_idx = self.model_choice.FindString(selection)
        if sel_idx == wx.NOT_FOUND:
            sel_idx = self.model_choice.FindString("Host Model")
        self.model_choice.SetSelection(sel_idx)
        self.model_choice.Bind(wx.EVT_CHOICE, self.on_model_choice)
        model_bar.Add(self.model_choice, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)

        model_desc = wx.StaticText(self, label=gui_strings.SETTINGS["target_model_desc"])
        model_desc.SetFont(gui_support.font_factory(11, wx.FONTWEIGHT_NORMAL))
        model_desc.SetForegroundColour(wx.Colour(128, 128, 128))
        model_bar.Add(model_desc, 1, wx.ALIGN_CENTER_VERTICAL)

        outer.Add(model_bar, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 12)
        outer.AddSpacer(8)

        # Sidebar + right ScrolledWindow container
        split = wx.BoxSizer(wx.HORIZONTAL)
        self.sidebar = wx.ListBox(self, style=wx.LB_SINGLE, size=(155, -1))
        self.sidebar.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
        self.sidebar.Bind(wx.EVT_LISTBOX, self._on_category_select)
        split.Add(self.sidebar, 0, wx.EXPAND | wx.RIGHT, 10)

        self.book = wx.Simplebook(self)
        split.Add(self.book, 1, wx.EXPAND)
        outer.Add(split, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 16)

        # Footer action bar
        footer = wx.BoxSizer(wx.HORIZONTAL)
        reset_btn = wx.Button(self, label=gui_strings.SETTINGS["reset_btn"], size=(135, 30))
        reset_btn.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
        reset_btn.Bind(wx.EVT_BUTTON, self.on_reset_settings)
        footer.Add(reset_btn, 0, wx.RIGHT, 8)

        self.rebuild_button = wx.Button(self, label=gui_strings.SETTINGS["rebuild_btn"], size=(155, 30))
        self.rebuild_button.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
        self.rebuild_button.Bind(wx.EVT_BUTTON, self.on_rebuild_opencore)
        self.rebuild_button.Enable(gui_support.CheckProperties(self.constants).host_can_build())
        footer.Add(self.rebuild_button, 0, wx.RIGHT, 8)

        return_btn = wx.Button(self, label=gui_strings.NAV["return_main"], size=(165, 30))
        return_btn.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
        return_btn.Bind(wx.EVT_BUTTON, self.on_return)
        footer.Add(return_btn, 0)

        outer.Add(footer, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP | wx.BOTTOM, 12)
        self.SetSizer(outer)
        self._reload_categories()

    def _reload_categories(self, preserve_category: str = None) -> None:
        self._building_pages = True
        try:
            self.settings = self._settings_schema()
            tabs = list(self.settings.keys())

            self.book.DeleteAllPages()
            self.sidebar.Clear()
            self.category_pages.clear()
            self.categories = tabs

            for tab in tabs:
                self.sidebar.Append(tab)
                page = self._build_category_page(tab, self.settings[tab])
                self.category_pages[tab] = page
                self.book.AddPage(page, tab)

            idx = tabs.index(preserve_category) if preserve_category in tabs else 0
            self.sidebar.SetSelection(idx)
            self.book.SetSelection(idx)
            self.Layout()
        finally:
            self._building_pages = False

    def _on_category_select(self, event: wx.Event) -> None:
        idx = self.sidebar.GetSelection()
        if idx != wx.NOT_FOUND:
            self.book.SetSelection(idx)

    def _build_category_page(self, category: str, entries: dict) -> wx.ScrolledWindow:
        page = wx.ScrolledWindow(self.book, style=wx.VSCROLL)
        page.SetScrollRate(0, 16)
        col = wx.BoxSizer(wx.VERTICAL)

        for label, info in entries.items():
            kind = info["type"]
            enabled = info.get("condition", True)

            if kind == "title":
                hdr = wx.StaticText(page, label=label)
                hdr.SetFont(gui_support.font_factory(15, wx.FONTWEIGHT_BOLD))
                col.Add(hdr, 0, wx.TOP | wx.BOTTOM, 6)
                col.Add(wx.StaticLine(page), 0, wx.EXPAND | wx.BOTTOM, 8)
                continue

            if kind == "custom":
                info["builder"](page, col)
                col.AddSpacer(8)
                continue

            if kind == "checkbox":
                cb = wx.CheckBox(page, label=label)
                cb.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_BOLD))
                cb.SetValue(bool(info.get("value", False)) if enabled else False)
                cb.Enable(enabled)
                cb.Bind(wx.EVT_CHECKBOX, lambda evt, cat=category, key=label: self._on_checkbox(evt, cat, key))
                col.Add(cb, 0, wx.BOTTOM, 2)

            elif kind == "spinctrl":
                row = wx.BoxSizer(wx.HORIZONTAL)
                spin = wx.SpinCtrl(page, value=str(info["value"]), min=info["min"], max=info["max"], size=(58, -1))
                spin.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_BOLD))
                spin.Bind(wx.EVT_TEXT, lambda evt, key=label, cat=category: self._on_spinctrl(evt, cat, key))
                row.Add(spin, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
                lbl = wx.StaticText(page, label=label)
                lbl.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_BOLD))
                row.Add(lbl, 0, wx.ALIGN_CENTER_VERTICAL)
                col.Add(row, 0, wx.BOTTOM, 2)

            elif kind == "button":
                btn = wx.Button(page, label=label, size=(240, 30))
                btn.SetFont(gui_support.font_factory(13, wx.FONTWEIGHT_NORMAL))
                btn.Enable(enabled)
                btn.Bind(wx.EVT_BUTTON, info["function"])
                col.Add(btn, 0, wx.BOTTOM, 4)

            desc_lines = [line for line in info.get("description", []) if line]
            if desc_lines:
                desc = wx.StaticText(page, label=" ".join(desc_lines))
                desc.SetFont(gui_support.font_factory(11, wx.FONTWEIGHT_NORMAL))
                if not enabled:
                    desc.SetForegroundColour(wx.Colour(128, 128, 128))
                desc.Wrap(415)
                col.Add(desc, 0, wx.LEFT | wx.BOTTOM, 10)
            else:
                col.AddSpacer(6)

        page.SetSizer(col)
        page.FitInside()
        return page

    @staticmethod
    def _read_prop(key: str, default):
        val = global_settings.GlobalEnviromentSettings().read_property(key)
        return default if val is None else val

    def _settings_schema(self) -> dict:
        target_model = self.constants.custom_model or self.constants.computer.real_model
        host_model = self.constants.computer.real_model
        host_is_dropped_t2 = utilities.is_unsupported_t2_mac(host_model)
        target_info = smbios_data.smbios_dictionary.get(target_model, {})
        has_switchable_gpu = "Switchable GPUs" in target_info
        can_stage_wifi = t2_wifi_firmware.get_verified_host_wifi_spec(self.constants.computer) is not None

        return {
            "App & Updates": {
                "General": {"type": "title"},
                "Ignore App Updates": {
                    "type": "checkbox",
                    "value": self._read_prop("IgnoreAppUpdates", self.constants.ignore_updates),
                    "variable": "IgnoreAppUpdates",
                    "constants_variable": "ignore_updates",
                    "description": ["Suppress automatic checks for OpenCore Legacy Patcher T2 release updates."],
                    "override_function": self._update_global_settings,
                },
                "Check for Updates": {
                    "type": "button",
                    "function": lambda event: self.app.check_for_updates_manual(),
                    "description": ["Check GitHub for a newer release of OpenCore Legacy Patcher T2."],
                },
                "Disable Reporting": {
                    "type": "checkbox",
                    "value": self._read_prop("DisableCrashAndAnalyticsReporting", False),
                    "variable": "DisableCrashAndAnalyticsReporting",
                    "description": ["Prevent sending crash and analytics reports."],
                    "override_function": self._update_global_settings,
                },
                "Statistics": {"type": "title"},
                "Populate Stats": {"type": "custom", "builder": self._build_app_stats},
            },
            "Apple T2": {
                "Diagnostics & SSV-Safe Wi-Fi": {"type": "title"},
                "Run T2 Pre-Flight Check": {
                    "type": "button",
                    "function": self.on_run_t2_preflight,
                    "condition": host_is_dropped_t2,
                    "description": [
                        "Inspect Startup Security Policy, bridgeOS version, AppleVTD IOMMU,",
                        "SIP, APFS SSV seal, NVRAM health, and Wi-Fi firmware status (read-only).",
                    ],
                },
                "Stage T2 Wi-Fi Firmware": {
                    "type": "button",
                    "function": self.on_stage_t2_wifi,
                    "condition": can_stage_wifi,
                    "description": [
                        "BCM4355 (MacBookAir8,1/8,2) and BCM4377b (MacBookAir9,1, MacBookPro15,4/16,3):",
                        "copy and SHA-256 verify local pre-Tahoe Apple firmware without breaking SSV.",
                    ],
                },
                "Security Model": {"type": "title"},
                "Populate T2 Security Summary": {"type": "custom", "builder": self._build_t2_security_summary},
            },
            "Boot & OpenCore": {
                "Boot Options": {"type": "title"},
                "Show OpenCore Boot Picker": {
                    "type": "checkbox",
                    "value": self.constants.showpicker,
                    "variable": "showpicker",
                    "description": ["When disabled, hold ESC in firmware to show the boot picker."],
                },
                "Boot Picker Timeout": {
                    "type": "spinctrl",
                    "value": self.constants.oc_timeout,
                    "variable": "oc_timeout",
                    "description": ["Seconds before selecting default entry (0 for no timeout)."],
                    "min": 0,
                    "max": 60,
                },
                "OpenCore Vaulting": {
                    "type": "checkbox",
                    "value": self.constants.vault,
                    "variable": "vault",
                    "description": ["Digitally sign OpenCore to prevent tampering or corruption."],
                },
                "Debug": {"type": "title"},
                "Verbose": {
                    "type": "checkbox",
                    "value": self.constants.verbose_debug,
                    "variable": "verbose_debug",
                    "description": ["Enable verbose kernel output during boot (-v)."],
                },
                "Kext Debugging": {
                    "type": "checkbox",
                    "value": self.constants.kext_debug,
                    "variable": "kext_debug",
                    "description": ["Use DEBUG kext variants and enable DebugEnhancer kernel logging."],
                },
                "OpenCore Debugging": {
                    "type": "checkbox",
                    "value": self.constants.opencore_debug,
                    "variable": "opencore_debug",
                    "description": ["Use DEBUG OpenCore binary and log OpenCore output to disk."],
                },
            },
            "Hardware": {
                "NVRAM & Storage": {"type": "title"},
                "NVRAM WriteFlash": {
                    "type": "checkbox",
                    "value": self.constants.nvram_write,
                    "variable": "nvram_write",
                    "description": ["Allow OpenCore to write to hardware NVRAM."],
                },
                "APFS Trim": {
                    "type": "checkbox",
                    "value": self.constants.apfs_trim_timeout,
                    "variable": "apfs_trim_timeout",
                    "description": ["Recommended for most SSDs; disable if experiencing third-party SSD timeouts."],
                },
                "Windows GMUX": {
                    "type": "checkbox",
                    "value": self.constants.dGPU_switch,
                    "variable": "dGPU_switch",
                    "description": ["Expose iGPU in Windows on dual-GPU T2 MacBook Pros (MacBookPro15,1 and 15,3)."],
                    "condition": has_switchable_gpu,
                },
                "Hibernation Work-around": {
                    "type": "checkbox",
                    "value": self.constants.disable_connectdrivers,
                    "variable": "disable_connectdrivers",
                    "description": ["Load minimum EFI drivers to avoid sleep/hibernation issues (may affect external boot)."],
                },
            },
        }

    def _build_t2_security_summary(self, page: wx.Window, col: wx.BoxSizer) -> None:
        note = wx.StaticText(
            page,
            label=(
                "Tahoe-dropped Apple T2 Macs boot macOS Tahoe with SIP enabled (0x0), AMFI active, "
                "and the APFS Signed System Volume sealed. OpenCore keeps SecureBootModel=Disabled, "
                "DisableIoMapper=False, DisableIoMapperMapping=False, and native SMBIOS/DataHub intact "
                "while Startup Security Utility is set to No Security. Root volume patching is not used."
            ),
        )
        note.SetFont(gui_support.font_factory(11, wx.FONTWEIGHT_NORMAL))
        note.Wrap(415)
        col.Add(note, 0, wx.BOTTOM, 8)

    def on_run_t2_preflight(self, event: wx.Event = None) -> None:
        gui_support.show_t2_preflight_dialog(self.app, self.constants)

    def on_stage_t2_wifi(self, event: wx.Event = None) -> None:
        gui_support.stage_t2_wifi_with_dialog(self.app, self.constants)

    def _build_app_stats(self, page: wx.Window, col: wx.BoxSizer) -> None:
        lines = (
            f"Application Information:\n"
            f"    Application Name: {self.constants.patcher_name}\n"
            f"    Application Version: {self.constants.patcher_version}\n"
            f"    Application Path: {self.constants.launcher_binary}\n"
            f"    Application Mount: {self.constants.payload_path}\n\n"
            f"Commit Information:\n"
            f"    Branch: {self.constants.commit_info[0]}\n"
            f"    Date: {self.constants.commit_info[1]}\n"
            f"    URL: {self.constants.commit_info[2] or 'N/A'}\n\n"
            f"Booted Information:\n"
            f"    Booted OS: XNU {self.constants.detected_os} ({self.constants.detected_os_version})\n"
            f"    Booted Patcher Version: {self.constants.computer.oclp_version}\n"
            f"    Booted OpenCore Version: {self.constants.computer.opencore_version}\n"
            f"    Booted OpenCore Disk: {self.constants.booted_oc_disk}\n\n"
            f"Hardware Information:\n    {pprint.pformat(self.constants.computer, indent=4)}\n"
        )
        self.app_stats = wx.TextCtrl(page, value=lines, size=(-1, 190), style=wx.TE_READONLY | wx.TE_MULTILINE | wx.TE_RICH2)
        self.app_stats.SetFont(gui_support.font_factory(12, wx.FONTWEIGHT_NORMAL))
        col.Add(self.app_stats, 0, wx.EXPAND | wx.BOTTOM, 8)

    def on_model_choice(self, event: wx.Event) -> None:
        selection = self.model_choice.GetStringSelection()
        if selection == "Host Model":
            self.constants.custom_model = None
            logging.info(f"Using Real Model: {self.constants.computer.real_model}")
            defaults.GenerateDefaults(self.constants.computer.real_model, True, self.constants)
        else:
            logging.info(f"Using Custom Model: {selection}")
            self.constants.custom_model = selection
            defaults.GenerateDefaults(self.constants.custom_model, False, self.constants)

        self.oc_settings_changed = True
        can_build = gui_support.CheckProperties(self.constants).host_can_build()
        self.rebuild_button.Enable(can_build)
        if hasattr(self.app, "refresh_menu"):
            self.app.refresh_menu()

        active_cat = self.categories[self.sidebar.GetSelection()] if self.sidebar.GetSelection() != wx.NOT_FOUND else None
        self._reload_categories(preserve_category=active_cat)

    def _on_checkbox(self, event: wx.Event, category: str, label: str) -> None:
        cb = event.GetEventObject()
        value = cb.GetValue()
        entry = self.settings[category][label]

        if "override_function" in entry:
            if entry["variable"] not in self._APP_ONLY_SETTINGS:
                self.oc_settings_changed = True
            entry["override_function"](entry["variable"], value, entry.get("constants_variable"))
            return

        self._update_setting(entry["variable"], value)
        if entry["variable"] == "kext_debug":
            self._update_setting("kext_variant", "DEBUG" if value else "RELEASE")
        self.oc_settings_changed = True

    def _on_spinctrl(self, event: wx.Event, category: str, label: str) -> None:
        if self._building_pages:
            return
        var = self.settings[category][label]["variable"]
        new_val = event.GetEventObject().GetValue()
        if getattr(self.constants, var, None) == new_val:
            return
        self._update_setting(var, new_val)
        self.oc_settings_changed = True

    def _update_setting(self, variable: str, value) -> None:
        logging.info(f"Updating Local Setting: {variable} = {value}")
        setattr(self.constants, variable, value)
        global_settings.GlobalEnviromentSettings().write_property(f"GUI:{variable}", "PYTHON_NONE_VALUE" if value is None else value)

    def _update_global_settings(self, variable: str, value, global_setting: str = None) -> None:
        logging.info(f"Updating Global Setting: {variable} = {value}")
        global_settings.GlobalEnviromentSettings().write_property(variable, "PYTHON_NONE_VALUE" if value is None else value)
        if global_setting is not None:
            self._update_setting(global_setting, value)

    def on_reset_settings(self, event: wx.Event = None) -> None:
        dlg = wx.MessageDialog(
            self.app,
            gui_strings.SETTINGS["reset_confirm_msg"],
            gui_strings.SETTINGS["reset_confirm_title"],
            wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING,
        )
        if dlg.ShowModal() != wx.ID_YES:
            return

        if not global_settings.GlobalEnviromentSettings().reset_settings(preserve_keys=["FirstLaunchWelcomeShown"]):
            wx.MessageDialog(self.app, gui_strings.SETTINGS["reset_error_msg"], "Error", wx.OK | wx.ICON_ERROR).ShowModal()
            return

        logging.info("Resetting settings to hardware defaults")
        fresh = constants.Constants()
        for attr in self._RESETTABLE_CONSTANTS:
            setattr(self.constants, attr, getattr(fresh, attr))

        defaults.GenerateDefaults(self.constants.computer.real_model, True, self.constants, ignore_settings_file=True)

        self.oc_settings_changed = True
        self.model_choice.SetSelection(self.model_choice.FindString("Host Model"))
        self.rebuild_button.Enable(gui_support.CheckProperties(self.constants).host_can_build())
        if hasattr(self.app, "refresh_menu"):
            self.app.refresh_menu()

        active_cat = self.categories[self.sidebar.GetSelection()] if self.sidebar.GetSelection() != wx.NOT_FOUND else None
        self._reload_categories(preserve_category=active_cat)

    def on_rebuild_opencore(self, event: wx.Event = None) -> None:
        if gui_support.CheckProperties(self.constants).host_can_build():
            self.app.navigate("build")

    def on_return(self, event: wx.Event = None) -> None:
        if self.oc_settings_changed and gui_support.CheckProperties(self.constants).host_can_build():
            dlg = wx.MessageDialog(
                self.app,
                gui_strings.SETTINGS["rebuild_prompt_msg"],
                gui_strings.SETTINGS["rebuild_prompt_title"],
                wx.YES_NO | wx.ICON_QUESTION,
            )
            if dlg.ShowModal() == wx.ID_YES:
                self.on_rebuild_opencore()
                return
        self.app.go_home()
