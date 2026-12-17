"""
macos_installer_handler.py: Handler for local macOS installers
"""

import logging
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import tempfile

from pathlib import Path
from typing import Optional, Union

from ..datasets import os_data

from . import (
    utilities,
    subprocess_wrapper
)

from ..volume import (
    can_copy_on_write,
    generate_copy_arguments
)


APPLICATION_SEARCH_PATH:  str = "/Applications"

MIN_INSTALLER_PARTITION_BYTES: int = 15_032_385_536
MIN_LISTED_PARTITION_BYTES: int = 1_000_000_000
PARTITION_CREATEINSTALLMEDIA_HEADROOM_BYTES: int = 500_000_000
ELIGIBLE_PARTITION_CONTENTS: tuple = ("Apple_HFS", "Apple_HFSX", "Microsoft Basic Data")
_PARTITION_NODE_RE = re.compile(r"^/dev/disk\d+s\d+$")
_WHOLE_DISK_NODE_RE = re.compile(r"^/dev/disk\d+$")

tmp_dir = tempfile.TemporaryDirectory()


def measure_installer_app_size(installer_path: Optional[Union[str, Path]]) -> int:
    """
    Calculate total apparent file size (bytes) inside a macOS installer .app bundle.
    """
    if not installer_path:
        return 0
    root = Path(installer_path)
    if not root.exists():
        return 0

    total_bytes = 0
    for dirpath, _, filenames in os.walk(root, followlinks=False):
        for name in filenames:
            try:
                total_bytes += os.lstat(os.path.join(dirpath, name)).st_size
            except OSError:
                continue
    return total_bytes


def compute_min_partition_bytes(installer_path: Optional[Union[str, Path]] = None) -> int:
    """
    Minimum GPT partition size required to flash a macOS installer onto a single partition.
    """
    app_bytes = measure_installer_app_size(installer_path)
    if app_bytes > 0:
        return max(app_bytes + PARTITION_CREATEINSTALLMEDIA_HEADROOM_BYTES, MIN_INSTALLER_PARTITION_BYTES)
    return MIN_INSTALLER_PARTITION_BYTES


def normalize_partition_identifier(partition: str, whole_disk: Optional[str] = None) -> Optional[str]:
    """
    Validate and normalize a macOS partition device node (e.g. 'disk4s3' -> '/dev/disk4s3').
    When whole_disk is supplied, enforces that the partition belongs to that parent disk.
    """
    if not partition or not isinstance(partition, str):
        return None
    part_node = partition.strip()
    if not part_node.startswith("/dev/"):
        part_node = f"/dev/{part_node}"
    if not _PARTITION_NODE_RE.fullmatch(part_node):
        return None

    if whole_disk is not None:
        disk_node = whole_disk.strip()
        if not disk_node.startswith("/dev/"):
            disk_node = f"/dev/{disk_node}"
        if not _WHOLE_DISK_NODE_RE.fullmatch(disk_node):
            return None
        if not part_node.startswith(f"{disk_node}s"):
            return None

    return part_node


def _read_diskutil_info_plist(device_identifier: str) -> Optional[dict]:
    """
    Query `diskutil info -plist` for a disk or partition, stripping corrupted
    XML control characters in MediaName/VolumeName if needed.
    """
    res = subprocess.run(["/usr/sbin/diskutil", "info", "-plist", device_identifier], stdout=subprocess.PIPE)
    raw = res.stdout.strip()
    if not raw:
        return None
    try:
        return plistlib.loads(raw)
    except Exception:
        decoded = raw.decode("utf-8", errors="ignore")
        sanitized = re.sub(r"(<key>(?:MediaName|VolumeName)</key>\s*<string>).*?(</string>)", r"\1\2", decoded, flags=re.DOTALL)
        try:
            return plistlib.loads(sanitized.encode("utf-8"))
        except Exception:
            return None


class InstallerCreation():

    def __init__(self) -> None:
        pass


    def install_macOS_installer(
        self,
        download_path: Union[str, Path],
        on_progress=None,
        on_phase=None,
    ) -> bool:
        """
        Installs InstallAssistant.pkg

        Parameters:
            download_path (str | Path): Directory containing InstallAssistant.pkg (or path to the .pkg itself)
            on_progress (callable, optional): Callback receiving float percent (0..100)
            on_phase (callable, optional): Callback receiving phase/status string

        Returns:
            bool: True if successful, False otherwise
        """

        logging.info("Extracting macOS installer from InstallAssistant.pkg")
        pkg_path = Path(download_path)
        if pkg_path.is_dir() or not pkg_path.name.endswith(".pkg"):
            pkg_path = pkg_path / "InstallAssistant.pkg"

        if not pkg_path.is_file():
            logging.error(f"InstallAssistant.pkg not found at {pkg_path}")
            return False

        try:
            required_space = pkg_path.stat().st_size
            free_space = shutil.disk_usage("/").free
            if free_space < required_space:
                logging.error(
                    "Not enough free disk space to extract InstallAssistant.pkg: "
                    f"{utilities.human_fmt(free_space)} available, "
                    f"{utilities.human_fmt(required_space)} required. "
                    "Please free up storage space and try again."
                )
                return False
        except OSError as exc:
            logging.error(f"Could not check free disk space: {exc}")
            return False

        if on_progress is not None or on_phase is not None:
            def _handle_line(line: str) -> None:
                pct, phase = utilities.parse_installer_progress_line(line)
                if pct is not None and on_progress is not None:
                    on_progress(pct)
                if phase is not None and on_phase is not None:
                    on_phase(phase)

            result = subprocess_wrapper.run_as_root_streaming(
                ["/usr/sbin/installer", "-verboseR", "-pkg", str(pkg_path), "-target", "/"],
                on_line=_handle_line,
            )
        else:
            result = subprocess_wrapper.run_as_root(
                ["/usr/sbin/installer", "-pkg", str(pkg_path), "-target", "/"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

        if result.returncode != 0:
            logging.info("Failed to install InstallAssistant")
            subprocess_wrapper.log(result)
            return False

        logging.info("InstallAssistant installed")
        return True


    def generate_installer_creation_script(
        self,
        tmp_location: str,
        installer_path: str,
        disk: str,
        target_partition: Optional[str] = None,
    ) -> bool:
        """
        Creates installer.sh to be piped to OCLP-Helper and run as admin.

        Script includes:
        - Format provided disk as HFS+ GPT, or format only target_partition via `diskutil eraseVolume`
        - Run createinstallmedia on provided disk or partition
        """

        normalized_partition = None
        if target_partition is not None:
            normalized_partition = normalize_partition_identifier(target_partition, disk)
            if normalized_partition is None:
                logging.error(f"Invalid target partition '{target_partition}' for disk '{disk}'")
                return False

        additional_args = ""
        script_location = Path(tmp_location) / Path("Installer.sh")

        # Due to a bug in createinstallmedia, running from '/Applications' may sometimes error:
        #   'Failed to extract AssetData/boot/Firmware/Manifests/InstallerBoot/*'
        # This affects native Macs as well even when manually invoking createinstallmedia

        # To resolve, we'll copy into our temp directory and run from there

        # Create a new tmp directory
        # Our current one is a disk image, thus CoW will not work
        global tmp_dir
        ia_tmp = tmp_dir.name

        logging.info(f"Creating temporary directory at {ia_tmp}")
        # Delete all files in tmp_dir
        for file in Path(ia_tmp).glob("*"):
            subprocess.run(["/bin/rm", "-rf", str(file)])

        # Copy installer to tmp
        if can_copy_on_write(installer_path, ia_tmp) is False:
            # Ensure we have enough space for the duplication when CoW is not supported
            space_available = utilities.get_free_space()
            space_needed = sum(f.stat().st_size for f in Path(installer_path).rglob("*") if f.is_file() and not f.is_symlink())
            if space_available < space_needed:
                logging.info("Not enough free space to create installer.sh")
                logging.info(f"{utilities.human_fmt(space_available)} available, {utilities.human_fmt(space_needed)} required")
                return False

        subprocess.run(generate_copy_arguments(installer_path, ia_tmp))

        # Adjust installer_path to point to the copied installer
        installer_path = Path(ia_tmp) / Path(Path(installer_path).name)
        if not Path(installer_path).exists():
            logging.info(f"Failed to copy installer to {ia_tmp}")
            return False

        # Verify code signature before executing
        createinstallmedia_path = str(Path(installer_path) / Path("Contents/Resources/createinstallmedia"))
        if subprocess.run(["/usr/bin/codesign", "-v", "-R=anchor apple", createinstallmedia_path]).returncode != 0:
            logging.info("Installer has broken code signature")
            return False

        plist_path = Path(installer_path) / Path("Contents/Info.plist")
        if plist_path.exists():
            with plist_path.open("rb") as plist_file:
                plist = plistlib.load(plist_file)
            if "DTPlatformVersion" in plist:
                version_parts = str(plist["DTPlatformVersion"]).split(".")
                if len(version_parts) >= 2 and version_parts[0] == "10":
                    try:
                        if int(version_parts[1]) < 13:
                            additional_args = f" --applicationpath {shlex.quote(str(installer_path))}"
                    except ValueError:
                        pass

        if script_location.exists():
            script_location.unlink()
        script_location.touch()

        with script_location.open("w") as script:
            if normalized_partition:
                quoted_part = shlex.quote(normalized_partition)
                quoted_cim = shlex.quote(createinstallmedia_path)
                script.write(
                    "#!/bin/bash\n"
                    f"if /usr/sbin/diskutil eraseVolume JHFS+ OCLP-Installer {quoted_part}; then\n"
                    '    info_plist="$(/usr/bin/mktemp)"\n'
                    "    trap '/bin/rm -f \"$info_plist\"' EXIT\n"
                    f'    /usr/sbin/diskutil info -plist {quoted_part} > "$info_plist"\n'
                    "    target_mount=\"$(/usr/libexec/PlistBuddy -c 'Print :MountPoint' \"$info_plist\" 2>/dev/null || true)\"\n"
                    '    if [ -z "$target_mount" ] || [ ! -d "$target_mount" ]; then\n'
                    f"        /usr/sbin/diskutil mount {quoted_part}\n"
                    f'        /usr/sbin/diskutil info -plist {quoted_part} > "$info_plist"\n'
                    "        target_mount=\"$(/usr/libexec/PlistBuddy -c 'Print :MountPoint' \"$info_plist\" 2>/dev/null || true)\"\n"
                    "    fi\n"
                    '    if [ -z "$target_mount" ] || [ ! -d "$target_mount" ]; then\n'
                    f'        echo "Failed to resolve mount point for {normalized_partition}" >&2\n'
                    "        exit 1\n"
                    "    fi\n"
                    '    /usr/bin/mdutil -i off "$target_mount" >/dev/null 2>&1 || true\n'
                    '    /usr/bin/touch "$target_mount/.metadata_never_index" >/dev/null 2>&1 || true\n'
                    f'    {quoted_cim} --volume "$target_mount" --nointeraction{additional_args}\n'
                    "fi\n"
                )
            else:
                script.write(f'''#!/bin/bash
erase_disk='/usr/sbin/diskutil eraseDisk HFS+ OCLP-Installer {disk}'
if $erase_disk; then
    /usr/bin/mdutil -i off /Volumes/OCLP-Installer >/dev/null 2>&1 || true
    /usr/bin/touch /Volumes/OCLP-Installer/.metadata_never_index >/dev/null 2>&1 || true
    "{createinstallmedia_path}" --volume /Volumes/OCLP-Installer --nointeraction{additional_args}
fi
            ''')
        if Path(script_location).exists():
            return True
        return False


    def list_disk_to_format(self) -> dict:
        """
        List applicable disks (and eligible GPT partitions) for macOS installer creation.
        Only lists disks that are:
        - 14GB or larger
        - External

        Current limitations:
        - Does not support PCIe based SD cards readers

        Returns:
            dict: Dictionary of disks
        """

        list_disks: dict = {}

        # TODO: AllDisksAndPartitions is not supported in Snow Leopard and older
        try:
            # High Sierra and newer
            disks = plistlib.loads(subprocess.run(["/usr/sbin/diskutil", "list", "-plist", "physical"], stdout=subprocess.PIPE).stdout.decode().strip().encode())
        except ValueError:
            # Sierra and older
            disks = plistlib.loads(subprocess.run(["/usr/sbin/diskutil", "list", "-plist"], stdout=subprocess.PIPE).stdout.decode().strip().encode())

        for disk in disks["AllDisksAndPartitions"]:
            disk_id = disk.get("DeviceIdentifier")
            if not disk_id:
                continue
            disk_info = _read_diskutil_info_plist(disk_id)
            if not disk_info:
                continue
            try:
                disk_node = disk_info["DeviceNode"]
                disk_size = disk_info["TotalSize"]
                is_internal = disk_info["Internal"]
            except KeyError:
                # Avoid crashing with CDs installed
                continue

            # Strip disks that are under 14GB (15,032,385,536 bytes)
            # createinstallmedia isn't great at detecting if a disk has enough space
            if disk_size <= MIN_INSTALLER_PARTITION_BYTES:
                continue
            # Strip internal disks as well (avoid user formatting their SSD/HDD)
            if is_internal is not False:
                continue

            scheme = disk_info.get("Content") or disk.get("Content", "")
            raw_partitions = disk.get("Partitions", [])
            has_efi = any(p.get("Content") == "EFI" for p in raw_partitions)
            eligible_partitions: dict = {}

            if scheme == "GUID_partition_scheme":
                for partition in raw_partitions:
                    part_id = partition.get("DeviceIdentifier")
                    part_content = partition.get("Content", "")
                    if not part_id or part_content not in ELIGIBLE_PARTITION_CONTENTS:
                        continue
                    part_info = _read_diskutil_info_plist(part_id)
                    if not part_info:
                        continue
                    if (
                        part_info.get("Internal") is True
                        or part_info.get("OSInternal") is True
                        or part_info.get("OSInternalMedia") is True
                        or part_info.get("MountPoint") == "/"
                        or part_info.get("WritableMedia") is False
                        or part_info.get("Writable") is False
                    ):
                        continue
                    part_size = part_info.get("TotalSize", partition.get("Size", 0))
                    if part_size < MIN_LISTED_PARTITION_BYTES:
                        continue
                    eligible_partitions[part_id] = {
                        "identifier": part_info.get("DeviceNode", f"/dev/{part_id}"),
                        "partition": part_id,
                        "name": part_info.get("VolumeName") or partition.get("VolumeName") or "Untitled",
                        "size": part_size,
                        "fs": part_info.get("FilesystemType", part_content),
                        "type": part_content,
                        "mount_point": part_info.get("MountPoint", ""),
                    }

            list_disks[disk_id] = {
                "identifier": disk_node,
                "name": disk_info.get("MediaName", "Disk"),
                "size": disk_size,
                "scheme": scheme,
                "has_efi": has_efi,
                "partitions": eligible_partitions,
            }

        return list_disks


class LocalInstallerCatalog:
    """
    Finds all macOS installers on the local machine.
    """

    def __init__(self) -> None:
        self.available_apps: dict = self._list_local_macOS_installers()


    def _list_local_macOS_installers(self) -> dict:
        """
        Searches for macOS installers in /Applications

        Returns:
            dict: A dictionary of macOS installers found on the local machine.

            Example:
                "Install macOS Big Sur Beta.app": {
                    "Short Name": "Big Sur Beta",
                    "Version": "11.0",
                    "Build": "20A5343i",
                    "Path": "/Applications/Install macOS Big Sur Beta.app",
                },
                etc...
        """

        application_list: dict = {}

        for application in Path(APPLICATION_SEARCH_PATH).iterdir():
            # Certain Microsoft Applications have strange permissions disabling us from reading them
            try:
                if not (Path(APPLICATION_SEARCH_PATH) / Path(application) / Path("Contents/Resources/createinstallmedia")).exists():
                    continue

                if not (Path(APPLICATION_SEARCH_PATH) / Path(application) / Path("Contents/Info.plist")).exists():
                    continue
            except PermissionError:
                continue

            try:
                application_info_plist = plistlib.load((Path(APPLICATION_SEARCH_PATH) / Path(application) / Path("Contents/Info.plist")).open("rb"))
            except (PermissionError, TypeError, plistlib.InvalidFileException):
                continue

            if "DTPlatformVersion" not in application_info_plist:
                continue
            if "CFBundleDisplayName" not in application_info_plist:
                continue

            app_version:  str = application_info_plist["DTPlatformVersion"]
            clean_name:   str = application_info_plist["CFBundleDisplayName"]
            app_sdk:      str = application_info_plist["DTSDKBuild"] if "DTSDKBuild" in application_info_plist else "Unknown"
            min_required: str = application_info_plist["LSMinimumSystemVersion"] if "LSMinimumSystemVersion" in application_info_plist else "Unknown"

            kernel:       int = 0
            try:
                kernel = int(app_sdk[:2])
            except ValueError:
                pass

            min_required = os_data.os_conversion.os_to_kernel(min_required) if min_required != "Unknown" else 0

            if min_required == os_data.os_data.sierra and kernel == os_data.os_data.ventura:
                # Ventura's installer requires El Capitan minimum
                # Ref: https://github.com/dortania/OpenCore-Legacy-Patcher/discussions/1038
                min_required = os_data.os_data.el_capitan

            # app_version can sometimes report GM instead of the actual version
            # This is a workaround to get the actual version
            if app_version.startswith("GM"):
                if kernel == 0:
                    app_version = "Unknown"
                else:
                    app_version = os_data.os_conversion.kernel_to_os(kernel)

            # Check if App Version is High Sierra or newer
            if kernel < os_data.os_data.high_sierra:
                continue

            results = self._parse_sharedsupport_version(Path(APPLICATION_SEARCH_PATH) / Path(application)/ Path("Contents/SharedSupport/SharedSupport.dmg"))
            if results[0] is not None:
                app_sdk = results[0]
            if results[1] is not None:
                app_version = results[1]

            application_list.update({
                application: {
                    "Short Name": clean_name,
                    "Version": app_version,
                    "Build": app_sdk,
                    "Path": application,
                    "Minimum Host OS": min_required,
                    "OS": kernel
                }
            })

        # Sort Applications by version
        application_list = {k: v for k, v in sorted(application_list.items(), key=lambda item: item[1]["Version"])}
        return application_list


    def _parse_sharedsupport_version(self, sharedsupport_path: Path) -> tuple:
        """
        Determine true version of macOS installer by parsing SharedSupport.dmg
        This is required due to Info.plist reporting the application version, not the OS version

        Parameters:
            sharedsupport_path (Path): Path to SharedSupport.dmg

        Returns:
            tuple: Tuple containing the build and OS version
        """

        detected_build: str = None
        detected_os:    str = None

        if not sharedsupport_path.exists():
            return (detected_build, detected_os)

        if not sharedsupport_path.name.endswith(".dmg"):
            return (detected_build, detected_os)


        # Create temporary directory to extract SharedSupport.dmg to
        with tempfile.TemporaryDirectory() as tmpdir:

            output = subprocess.run(
                [
                    "/usr/bin/hdiutil", "attach", "-noverify", sharedsupport_path,
                    "-mountpoint", tmpdir,
                    "-nobrowse",
                ],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT
            )

            if output.returncode != 0:
                return (detected_build, detected_os)


            ss_info_files = [
                Path("SFR/com_apple_MobileAsset_SFRSoftwareUpdate/com_apple_MobileAsset_SFRSoftwareUpdate.xml"),
                Path("com_apple_MobileAsset_MacSoftwareUpdate/com_apple_MobileAsset_MacSoftwareUpdate.xml")
            ]

            for ss_info in ss_info_files:
                if not Path(tmpdir / ss_info).exists():
                    continue
                plist = plistlib.load((tmpdir / ss_info).open("rb"))
                if "Assets" in plist:
                    if "Build" in plist["Assets"][0]:
                        detected_build = plist["Assets"][0]["Build"]
                    if "OSVersion" in plist["Assets"][0]:
                        detected_os = plist["Assets"][0]["OSVersion"]

            # Unmount SharedSupport.dmg
            subprocess.run(["/usr/bin/hdiutil", "detach", tmpdir], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

        return (detected_build, detected_os)