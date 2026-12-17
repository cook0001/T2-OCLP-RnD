"""
updates.py: Check for OpenCore Legacy Patcher T2 binary updates.
"""

import logging
import requests

from typing import Optional, Union
from packaging import version

from . import global_settings, network_handler

from .. import constants


REPO_LATEST_RELEASE_URL: str = "https://api.github.com/repos/cook0001/T2-OCLP-RnD/releases/latest"


class CheckBinaryUpdates:
    def __init__(self, global_constants: constants.Constants) -> None:
        self.constants: constants.Constants = global_constants
        try:
            self.binary_version = version.parse(self.constants.patcher_version)
        except version.InvalidVersion:
            assert self.constants.special_build is True, "Invalid version number for binary"
            self.binary_version = version.parse("0.0.0")

        self.latest_details = None
        self.last_error: Optional[str] = None

    @classmethod
    def should_auto_check(
        cls,
        global_constants: constants.Constants,
        settings: Optional[global_settings.GlobalEnviromentSettings] = None,
    ) -> bool:
        if global_constants.special_build is True:
            return False
        env_settings = settings or global_settings.GlobalEnviromentSettings()
        return env_settings.read_property("IgnoreAppUpdates") is not True

    @classmethod
    def is_version_skipped(
        cls,
        target_version: Union[str, version.Version],
        settings: Optional[global_settings.GlobalEnviromentSettings] = None,
    ) -> bool:
        env_settings = settings or global_settings.GlobalEnviromentSettings()
        skipped = env_settings.read_property("SkippedAppVersion")
        return isinstance(skipped, str) and skipped == str(target_version)

    @classmethod
    def skip_version(
        cls,
        target_version: Union[str, version.Version],
        settings: Optional[global_settings.GlobalEnviromentSettings] = None,
    ) -> None:
        env_settings = settings or global_settings.GlobalEnviromentSettings()
        env_settings.write_property("SkippedAppVersion", str(target_version))

    @classmethod
    def clear_skipped_version(
        cls,
        settings: Optional[global_settings.GlobalEnviromentSettings] = None,
    ) -> None:
        env_settings = settings or global_settings.GlobalEnviromentSettings()
        env_settings.delete_property("SkippedAppVersion")

    def check_if_newer(self, target_version: Union[str, version.Version]) -> bool:
        if self.constants.special_build is True:
            return False
        return self._check_if_build_newer(target_version, self.binary_version)

    def _check_if_build_newer(
        self,
        first_version: Union[str, version.Version],
        second_version: Union[str, version.Version],
    ) -> bool:
        if not isinstance(first_version, version.Version):
            try:
                first_version = version.parse(first_version)
            except version.InvalidVersion:
                return True

        if not isinstance(second_version, version.Version):
            try:
                second_version = version.parse(second_version)
            except version.InvalidVersion:
                return False

        if first_version == second_version:
            if not (self.constants.commit_info[0] or "").startswith("refs/tags"):
                return True

        return first_version > second_version

    def check_binary_updates(self, force: bool = False) -> Optional[dict]:
        """
        Check if a newer OpenCore-Patcher.pkg release is available on GitHub.
        """
        self.last_error = None

        if self.constants.special_build is True:
            return None

        if self.latest_details and not force:
            return self.latest_details

        release_api_url = getattr(self.constants, "repo_releases_api", REPO_LATEST_RELEASE_URL)
        response = network_handler.NetworkUtilities().get(release_api_url)
        if response is None:
            self.last_error = "No response from update server"
            return None

        status_code = getattr(response, "status_code", None)
        if isinstance(status_code, int) and status_code != 200:
            self.last_error = f"HTTP {status_code}"
            return None

        try:
            data_set = response.json()
        except (ValueError, requests.exceptions.RequestException) as error:
            self.last_error = str(error)
            return None

        if not isinstance(data_set, dict) or "tag_name" not in data_set:
            self.last_error = "Invalid release metadata"
            return None

        try:
            latest_remote_version = version.parse(data_set["tag_name"])
        except version.InvalidVersion:
            self.last_error = "Invalid version tag"
            return None

        if not self._check_if_build_newer(latest_remote_version, self.binary_version):
            return None

        assets_by_name = {}
        for asset in data_set.get("assets", []):
            logging.info(f"Found asset: {asset['name']}")
            assets_by_name[asset["name"]] = asset

        changelog = (data_set.get("body") or "").split("## Asset Information")[0].strip()

        asset = assets_by_name.get("OpenCore-Patcher.pkg")
        if asset is not None:
            self.latest_details = {
                "Name": asset["name"],
                "Version": latest_remote_version,
                "Link": asset["browser_download_url"],
                "Github Link": f"{self.constants.repo_link}/releases/tag/{latest_remote_version}",
                "Changelog": changelog,
            }
            return self.latest_details

        return None
