"""
gui_strings.py: Centralized user-facing UI strings for OpenCore Legacy Patcher T2.
"""


APP_NAME = "OpenCore Legacy Patcher T2"

NAV = {
    "return_main": "Return to Main Menu",
    "back": "Back",
    "close": "Close",
    "cancel": "Cancel",
    "refresh": "Refresh",
    "copy_log": "Copy Log",
    "copied_log": "Copied!",
    "reveal_log": "Reveal Log",
}

MAIN_MENU = {
    "build_title": "Build and Install OpenCore",
    "build_desc": "Build a T2 OpenCore configuration and\ninstall it to an internal or USB drive.",
    "installer_title": "Create macOS Installer",
    "installer_desc": "Download macOS or flash an existing\ninstaller onto a USB drive.",
    "t2_tools_title": "T2 Pre-Flight & Wi-Fi",
    "t2_tools_desc": "Check T2 readiness, SSV seal status,\nand stage SSV-safe Wi-Fi firmware.",
    "help_title": "Help & Resources",
    "help_desc": "Guides, troubleshooting docs, and\ncommunity support links.",
    "settings": "Settings",
    "credits": "Credits",
    "unsupported_config_title": "Unsupported Configuration Detected!",
    "unsupported_config_msg": (
        "This Mac is booting OpenCore built for a different model ({build_model}).\n\n"
        "Configs are tailored per model and should not be reused across different Macs.\n\n"
        "Please build and install a new OpenCore config, then reboot."
    ),
    "post_update_title": "Update Successful!",
    "post_update_msg": (
        "OpenCore Legacy Patcher T2 has been updated to {version}.\n\n"
        "Would you like to rebuild and reinstall OpenCore?"
    ),
    "update_available_title": "A new version of OpenCore Legacy Patcher T2 is available!",
    "update_available_desc": "Version {new_version} is available (currently running {current_version}). Would you like to update?",
    "changelog_unavailable": "## Unable to fetch changelog\n\nPlease check the GitHub release page for details.",
    "dismiss": "Dismiss",
    "skip_version": "Skip This Version",
    "view_github": "View on GitHub",
    "download_install": "Download and Install",
    "update_badge": "Update Available: v{version}",
    "check_updates_menu": "&Check for Updates...",
    "settings_menu": "&Settings...\tCtrl+,",
    "reveal_log_menu": "&Reveal Log File\tCtrl+L",
    "quit_menu": "&Quit OpenCore Legacy Patcher T2\tCtrl+Q",
    "settings_busy_msg": "Cannot open Settings while {reason} is in progress.",
    "up_to_date_title": "No Updates Available",
    "up_to_date_msg": "OpenCore Legacy Patcher T2 {version} is up to date.",
    "special_build_update_msg": "Special builds ({version}) do not receive automatic updates.",
    "update_check_failed_title": "Update Check Failed",
    "update_check_failed_msg": "Unable to check for updates right now.\n\nPlease check your internet connection or try again later.",
    "update_check_busy_msg": "Cannot check for updates while {reason} is in progress.",
    "welcome_title": "Welcome",
    "credits_title": "Credits",
}

ABOUT = {
    "title": "About",
    "tagline": "OpenCore EFI builder and SSV-safe Wi-Fi staging\nfor Tahoe-dropped Apple T2 Macs.",
}

HELP = {
    "title": "Help & Support Resources",
    "subtitle": "Documentation and support links for OpenCore Legacy Patcher T2:",
    "t2_guide": "OpenCore Legacy Patcher T2 Guide",
    "t2_repo": "GitHub Repository & Releases",
    "t2_kext_docs": "T2TahoeFixup Documentation",
    "report_issue": "Report an Issue",
    "discord": "Unsupported Mac Discord",
}

DOWNLOAD = {
    "title": "Downloading: {item}",
    "preparing": "Preparing download...",
    "cancel_title": "Cancel Download",
    "cancel_msg": "Are you sure you want to cancel this download?",
    "failed_msg": "Download failed:\n{error}",
}

BUILD = {
    "title": "Build and Install OpenCore",
    "install_button": "Install OpenCore to Disk",
    "error_title": "Error Building OpenCore",
    "error_msg": "An error occurred while building OpenCore.",
    "done_title": "OpenCore Build Complete",
    "done_msg": "Would you like to install the built OpenCore configuration to a disk now?",
    "install_now": "Install to Disk",
    "view_log": "View Build Log",
    "wifi_stage_title": "Stage SSV-Safe Wi-Fi Firmware?",
    "wifi_stage_msg": (
        "{model} ({chip}) lost stock Wi-Fi firmware in macOS Tahoe.\n\n"
        "Verified local pre-Tahoe donor firmware has not been staged under "
        "/usr/local/share/firmware/wifi/{subdir}/ yet. Staging keeps SIP enabled and "
        "the APFS Signed System Volume sealed.\n\n"
        "Stage Wi-Fi firmware now before building OpenCore?"
    ),
    "wifi_stage_now": "Stage Wi-Fi Now",
    "wifi_build_anyway": "Build Without Staging",
}

INSTALL_OC = {
    "title": "Install OpenCore",
    "fetching_disks": "Scanning local disks...",
    "select_disk": "Select a target disk to install OpenCore onto:",
    "gpt_note": "Missing a disk? Ensure it is GUID/GPT partitioned with a FAT32 EFI partition.",
    "booted_note": "Marked disk (*): Currently booted OpenCore drive.",
    "no_disks": "No eligible GPT/FAT32 disks found.",
    "search_again": "Scan Disks Again",
    "volumes_title": "Select EFI Partition on {disk}",
    "installing_title": "Installing OpenCore to {partition}",
    "reboot_msg": "OpenCore has finished installing to disk.\n\nReboot, hold the Option key, and choose EFI Boot / OpenCore.\n\nWould you like to reboot now?",
    "eject_msg": "OpenCore has finished installing to disk.\n\nYou can eject the drive, insert it into the {model}, reboot holding Option, and select EFI Boot.",
    "windows_esp_title": "Windows Boot Loader Detected",
    "windows_esp_msg": (
        "Partition {partition} already contains a Windows EFI bootloader "
        "(EFI/Microsoft/Boot/bootmgfw.efi).\n\n"
        "Sharing an EFI partition with Windows can cause boot conflicts when using "
        "macOS Startup Disk, Windows Boot Camp Control Panel, or Windows Update.\n\n"
        "For dual-boot setups, create a separate 200 MB MS-DOS (FAT) partition in Disk Utility "
        "(for example, named OPENCORE) and install OpenCore there instead.\n\n"
        "Do you still want to install OpenCore onto {partition}?"
    ),
    "windows_esp_boot_efi_note": (
        "\n\nNote: boot_efi mode is enabled and will overwrite EFI/BOOT/BOOTx64.efi on this partition."
    ),
}

T2_TOOLS = {
    "title": "T2 Pre-Flight & Wi-Fi",
    "fetching": "Inspecting Apple T2 firmware, SIP, SSV seal, and Wi-Fi status...",
    "refresh_btn": "Refresh Status",
    "stage_local_btn": "Stage {chip} Wi-Fi Firmware",
    "stage_default_btn": "Stage Wi-Fi Firmware",
    "stage_external_btn": "Stage to External Volume...",
    "select_target_vol": "Select target macOS Tahoe volume (e.g. /Volumes/Tahoe - Data)",
    "native_wifi_note": "This Mac uses native BCM4364 Wi-Fi, which works out of the box in macOS Tahoe with no firmware staging needed.",
    "dropped_wifi_staged_note": "Verified {chip} firmware is staged under /usr/local/share/firmware/wifi/{subdir}/ (SSV untouched).",
    "dropped_wifi_missing_note": "Stage verified pre-Tahoe {chip} donor firmware into /usr/local/share/firmware/wifi/{subdir}/ before booting macOS Tahoe.",
}

INSTALLER = {
    "choice_title": "Create macOS Installer",
    "download_btn": "Download macOS Installer",
    "existing_btn": "Use Existing macOS Installer",
    "fetching_catalog": "Fetching available macOS installers...",
    "catalog_title": "Select macOS Installer to Download",
    "copy_link": "Copy Link",
    "copied_msg": "Download link copied to clipboard.",
    "show_older": "Show Older / Beta Versions",
    "extracting_title": "Extracting macOS Installer",
    "extracting_desc": "Extracting InstallAssistant.pkg... This may take several minutes.",
    "extract_ok": "Successfully extracted macOS installer.",
    "extract_fail": "Failed to extract macOS installer.",
    "cancel_after_step1": "Cancel After Step 1",
    "cancel_after_step1_pending": "Will Cancel After Step 1",
    "cancel_step1_msg": (
        "Flashing the macOS installer runs as root via Apple's createinstallmedia tool and cannot be aborted mid-write without leaving the USB drive partially erased.\n\n"
        "Cancel automatically after Step 1 finishes (skipping installer integrity verification)?"
    ),
    "cancel_step2_msg": "Are you sure you want to cancel installer integrity verification?",
    "cancelled_title": "Installer Creation Cancelled",
    "cancelled_msg": "Installer preparation was cancelled before completion.",
    "flash_prompt_title": "Create macOS Installer?",
    "flash_prompt_msg": "Finished extracting the installer. Would you like to flash it to a USB drive now?",
    "fetching_local": "Scanning /Applications for macOS installers...",
    "select_local": "Select a local macOS Installer:",
    "no_local": "No macOS installers found in /Applications.",
    "fetching_usb": "Scanning local disks...",
    "select_usb": "Select target USB or external drive:",
    "no_usb": "No eligible USB or external disks found.",
    "rescan_usb": "Rescan Disks",
    "select_target_title": "Select Target on {disk}",
    "erase_disk_btn": "Erase Entire Disk: {disk} ({size})",
    "or_select_partition": "Or erase a single existing GPT partition (keeps EFI and other partitions):",
    "no_efi_note": "Note: This disk has no EFI partition. Install OpenCore on another drive or erase the entire disk.",
    "tahoe_fusion_title": "Fusion Drive Not Supported in macOS Tahoe",
    "tahoe_fusion_msg": (
        "A Fusion Drive was detected on this Mac. Apple removed APFS Fusion Drive support "
        "in macOS Tahoe 26, so Fusion containers cannot be mounted and appear as split drives.\n\n"
        "To install macOS Tahoe, back up your data, split the Fusion Drive, and install onto a "
        "standalone SSD, or use macOS Sequoia 15 to keep your Fusion Drive intact."
    ),
}

SETTINGS = {
    "title": "Settings",
    "target_model": "Target Model",
    "target_model_desc": "Select any Tahoe-dropped Apple T2 Mac for external EFI builds.",
    "reset_btn": "Reset Settings",
    "rebuild_btn": "Rebuild OpenCore",
    "reset_confirm_title": "Reset Settings?",
    "reset_confirm_msg": "Reset all OpenCore Legacy Patcher T2 settings back to defaults?\n\nThis removes saved overrides in /Users/Shared/.com.dortania.opencore-legacy-patcher.plist.",
    "reset_error_msg": "Failed to reset settings file. Check permissions on /Users/Shared/.com.dortania.opencore-legacy-patcher.plist.",
    "rebuild_prompt_title": "Rebuild OpenCore?",
    "rebuild_prompt_msg": "OpenCore build settings were modified.\n\nWould you like to apply these settings and rebuild OpenCore now?",
}
