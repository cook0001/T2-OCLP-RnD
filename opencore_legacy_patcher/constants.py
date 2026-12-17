"""
constants.py: Versioning, file paths, and runtime settings for OpenCore Legacy Patcher T2.
"""

import os
import tempfile
from pathlib   import Path
from typing    import Optional
from packaging import version

from .detections import device_probe


class Constants:
    def __init__(self) -> None:
        # Patcher Versioning
        self.patcher_version:                 str = "3.0.0"
        self.copyright_date:                  str = "Copyright © 2020-2025 Dortania and OpenCore Legacy Patcher contributors; Fork © 2026 Daniel Cook"
        self.patcher_name:                    str = "OpenCore Legacy Patcher T2"

        # URLs
        self.discord_link:                    str = "https://discord.gg/rqdPgH8xSN"
        self.guide_link:                      str = "https://t2oclp.patchcraft.dev/"
        self.repo_slug:                       str = "cook0001/T2-OCLP-RnD"
        self.repo_link:                       str = f"https://github.com/{self.repo_slug}"
        self.repo_releases_api:               str = f"https://api.github.com/repos/{self.repo_slug}/releases/latest"
        self.repo_releases_list_api:          str = f"https://api.github.com/repos/{self.repo_slug}/releases?per_page=10"
        self.repo_branches_api:               str = f"https://api.github.com/repos/{self.repo_slug}/branches"

        # OpenCore Versioning
        # https://github.com/acidanthera/OpenCorePkg
        self.opencore_version: str = "1.0.9"

        # Kext Versioning
        ## Acidanthera
        self.lilu_version:               str = "1.7.2"
        self.debugenhancer_version:      str = "1.1.1"

        ## T2TahoeFixup / T2WLAN
        ## https://github.com/cook0001/T2TahoeFixup
        self.t2tahoefixup_version:     str = "1.2.0"
        self.t2wlan_injector_version:  str = "1.2.0"
        self.t2wlan_hashstore_version: str = "1.2.0"

        # Resource paths
        self.current_path:  Path = Path(__file__).parent.parent.resolve()
        self.original_path: Path = Path(__file__).parent.parent.resolve()
        self.payload_path:  Path = self.current_path / Path("payloads")
        self._download_path_override: Optional[Path] = None

        # Runtime state
        self.gui_mode:                  bool = False
        self.cli_mode:                  bool = True
        self.validate:                  bool = False
        self.recovery_status:           bool = False
        self.ignore_updates:            bool = False
        self.wxpython_variant:          bool = True
        self.has_checked_updates:       bool = False
        self.host_is_hackintosh:        bool = False
        self.launcher_binary:            str = None
        self.launcher_script:            str = None
        self.booted_oc_disk:             str = None
        self.unpack_thread                   = None
        self.update_stage:               int = 0
        self.log_filepath:              Path = None
        self.thread_sleep_interval:    float = 0.05

        self.commit_info: tuple = (None, None, None)  # (Branch, Commit Date, Commit URL)

        # Hardware
        self.computer: device_probe.Computer = None  # type: ignore
        self.custom_model:     Optional[str] = None

        # OpenCore Settings
        self.opencore_debug: bool = False
        self.boot_efi:       bool = False
        self.showpicker:     bool = True
        self.nvram_write:    bool = True
        self.oc_timeout:      int = 5

        # Kext Settings
        self.kext_debug:  bool = False
        self.kext_variant: str = "RELEASE"

        # NVRAM Settings
        self.verbose_debug: bool = False

        # Security
        self.vault:          bool = False

        # OS Settings
        self.detected_os:         int = 0
        self.detected_os_minor:   int = 0
        self.detected_os_build:   str = ""
        self.detected_os_version: str = ""

        # T2 Hardware Options
        self.dGPU_switch:            bool = False
        self.disable_connectdrivers: bool = False
        self.apfs_trim_timeout:      bool = True

        # Payload / staging internals
        self._payload_router = None
        self.payload_mount_error:    str = ""
        self._staging_path_override: Optional[Path] = None
        self._staging_temp_dir = None

    @property
    def special_build(self):
        """
        Special builds use non-PEP440 versions and do not receive automatic updates.
        """
        try:
            version.parse(self.patcher_version)
            return False
        except version.InvalidVersion:
            return True

    # Support Disk Image
    @property
    def payload_path_dmg(self):
        return self.original_path / Path("payloads.dmg")

    # OpenCore
    @property
    def opencore_zip_source(self):
        return self.payload_path / Path(f"OpenCore/OpenCore-{'DEBUG' if self.opencore_debug is True else 'RELEASE'}.zip")

    @property
    def plist_template(self):
        return self.payload_path / Path("Config/config.plist")

    # Drivers
    @property
    def sequoia_apfs_driver_path(self):
        return self.payload_path / Path("Drivers/apfs_aligned.efi")

    @property
    def diags_launcher_path(self):
        return self.payload_path / Path("Drivers/diags.efi")

    @property
    def installer_sh_path(self):
        return self.payload_path / Path("Installer.sh")

    # Kexts
    @property
    def payload_kexts_path(self):
        return self.payload_path / Path("Kexts")

    @property
    def lilu_path(self):
        return self.payload_kexts_path / Path(f"Acidanthera/Lilu-v{self.lilu_version}-{self.kext_variant}.zip")

    @property
    def debugenhancer_path(self):
        return self.payload_kexts_path / Path(f"Acidanthera/DebugEnhancer-v{self.debugenhancer_version}-{self.kext_variant}.zip")

    @property
    def t2tahoefixup_path(self):
        return self.payload_kexts_path / Path(f"T2/T2TahoeFixup-{self.t2tahoefixup_version}-Release.zip")

    @property
    def t2wlan_injector_path(self):
        return self.payload_kexts_path / Path(f"T2/T2WLANInjector-{self.t2wlan_injector_version}.zip")

    @property
    def t2wlan_hashstore_path(self):
        return self.payload_kexts_path / Path(f"T2/T2WLANHashstore-{self.t2wlan_hashstore_version}-Release.zip")

    # Build Location
    @property
    def build_path(self):
        return self.current_path / Path("Build-Folder/")

    @property
    def opencore_release_folder(self):
        return self.build_path / Path("OpenCore-Build")

    @property
    def opencore_zip_copied(self):
        return self.build_path / Path(f"OpenCore-{'DEBUG' if self.opencore_debug is True else 'RELEASE'}.zip")

    @property
    def oc_folder(self):
        return self.opencore_release_folder / Path("EFI/OC/")

    @property
    def plist_path(self):
        return self.oc_folder / Path("config.plist")

    @property
    def acpi_path(self):
        return self.oc_folder / Path("ACPI")

    @property
    def drivers_path(self):
        return self.oc_folder / Path("Drivers")

    @property
    def kexts_path(self):
        return self.oc_folder / Path("Kexts")

    @property
    def resources_path(self):
        return self.oc_folder / Path("Resources")

    # Tools
    @property
    def disklabel_path(self):
        return self.payload_path / Path("OpenCore/disklabel")

    @property
    def vault_path(self):
        return self.payload_path / Path("Tools/CreateVault/sign.command")

    @property
    def ocvalidate_path(self):
        return self.payload_path / Path("OpenCore/ocvalidate")

    # Icons
    @property
    def icns_resource_path(self):
        bundle_resources = Path(self.launcher_binary).parent.parent / Path("Resources")
        if self.launcher_script or not bundle_resources.exists():
            return self.payload_path / Path("Icon/AppIcons")
        return bundle_resources

    @property
    def app_icon_path(self):
        return self.payload_path / Path("Icon/AppIcons/OC-Patcher.icns")

    @property
    def icon_path_external(self):
        return self.payload_path / Path("Icon/DriveIcons/External/.VolumeIcon.icns")

    @property
    def icon_path_internal(self):
        return self.payload_path / Path("Icon/DriveIcons/Internal/.VolumeIcon.icns")

    @property
    def icon_path_sd(self):
        return self.payload_path / Path("Icon/DriveIcons/SD-Card/.VolumeIcon.icns")

    @property
    def icon_path_ssd(self):
        return self.payload_path / Path("Icon/DriveIcons/SSD/.VolumeIcon.icns")

    @property
    def icon_path_macos_generic(self):
        return self.icns_resource_path / Path("Generic.icns")

    @property
    def icon_path_macos_big_sur(self):
        return self.icns_resource_path / Path("BigSur.icns")

    @property
    def icon_path_macos_monterey(self):
        return self.icns_resource_path / Path("Monterey.icns")

    @property
    def icon_path_macos_ventura(self):
        return self.icns_resource_path / Path("Ventura.icns")

    @property
    def icon_path_macos_sonoma(self):
        return self.icns_resource_path / Path("Sonoma.icns")

    @property
    def icon_path_macos_sequoia(self):
        return self.icns_resource_path / Path("Sequoia.icns")

    @property
    def icon_path_macos_tahoe(self):
        return self.icns_resource_path / Path("Tahoe.icns")

    @property
    def gui_path(self):
        return self.payload_path / Path("Icon/Resources.zip")

    @property
    def download_path(self) -> Path:
        if self._download_path_override is not None:
            return self._download_path_override
        return self.payload_path

    @property
    def staging_path(self) -> Path:
        """
        Writable local filesystem directory for large ephemeral downloads and staging,
        kept outside the encrypted HFS+ payloads.dmg shadow overlay.
        """
        if self._staging_path_override is not None:
            return self._staging_path_override
        if self._download_path_override is not None:
            return self._download_path_override
        if self.current_path != self.original_path:
            return self.current_path / "staging"
        if self.current_path.exists() and os.access(self.current_path, os.W_OK):
            return self.current_path / "staging"
        if self._staging_temp_dir is None:
            self._staging_temp_dir = tempfile.TemporaryDirectory(prefix="oclp-staging-")
        return Path(self._staging_temp_dir.name)

    @property
    def install_assistant_path(self) -> Path:
        return self.staging_path / "InstallAssistant.pkg"

    @property
    def icons_path(self):
        return [
            str(self.icon_path_macos_generic),
            str(self.icon_path_macos_big_sur),
            str(self.icon_path_macos_monterey),
            str(self.icon_path_macos_ventura),
            str(self.icon_path_macos_sonoma),
            str(self.icon_path_macos_sequoia),
            str(self.icon_path_macos_tahoe),
        ]
