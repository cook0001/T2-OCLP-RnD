"""
package.py: Generate OpenCore-Patcher.pkg and OpenCore-Patcher-Uninstaller.pkg.
"""

import tempfile
import macos_pkg_builder

from pathlib import Path

from opencore_legacy_patcher import constants
from .package_scripts import GenerateScripts


class GeneratePackage:
    """
    Generate OpenCore Legacy Patcher T2 installer and uninstaller packages.
    """

    def __init__(
        self,
        app_path: Path = Path("./dist/OpenCore-Patcher.app"),
        include_uninstaller: bool = True,
    ) -> None:
        self._include_uninstaller = bool(include_uninstaller)
        self._app_path = str(app_path)
        self._files = {
            self._app_path: "/Library/Application Support/Dortania/OpenCore-Patcher.app",
            "./ci_tooling/privileged_helper_tool/com.dortania.opencore-legacy-patcher.privileged-helper": "/Library/PrivilegedHelperTools/com.dortania.opencore-legacy-patcher.privileged-helper",
        }

    def _generate_installer_welcome(self) -> str:
        c = constants.Constants()
        welcome = (
            "# Overview\n"
            f"This package will install {c.patcher_name} (v{c.patcher_version}) on your system.\n\n"
            "This release supports **Tahoe-dropped Apple T2 Intel Macs only** "
            "(`iMacPro1,1`, `MacBookAir8,1/8,2/9,1`, `MacBookPro15,1-15,4`, `MacBookPro16,3`, `Macmini8,1`). "
            "For non-T2 Macs, use [cook0001/OpenCore-Legacy-Patcher](https://github.com/cook0001/OpenCore-Legacy-Patcher).\n\n"
            "Additionally, a shortcut for OpenCore-Patcher.app will be added in the `/Applications` folder.\n\n"
            "This package does not build or install an OpenCore EFI automatically. "
            "Tahoe-dropped Apple T2 Macs keep SIP enabled and the APFS Signed System Volume sealed with no root patching required.\n\n"
            f"For more information, see our [documentation]({c.guide_link}) and [GitHub repository]({c.repo_link}).\n\n"
            "*This product includes software developed by Dortania and OpenCore Legacy Patcher contributors. "
            "Independent fork maintained by Daniel Cook (cook0001); not affiliated with Dortania or Apple Inc.*\n\n"
            "## Files Installed\n\n"
            "Installation of this package will add the following files to your system:"
        )
        for _, value in self._files.items():
            welcome += f"\n\n- `{value}`"
        return welcome

    def _generate_uninstaller_welcome(self) -> str:
        c = constants.Constants()
        return (
            "# Application Uninstaller\n"
            f"This package will uninstall {c.patcher_name} and its Privileged Helper Tool from your system.\n\n"
            "This will not remove any OpenCore EFI configurations or staged Wi-Fi firmware under `/usr/local/share/firmware/wifi/`.\n\n"
            f"For more information, see our [documentation]({c.guide_link}) and [GitHub repository]({c.repo_link})."
        )

    def _generate_pkg_license(self) -> str:
        c = constants.Constants()
        license_path = Path("LICENSE.txt")
        license_body = license_path.read_text(encoding="utf-8").strip() if license_path.is_file() else ""
        return (
            f"# {c.patcher_name} License\n\n"
            "This product includes software developed by Dortania and OpenCore Legacy Patcher contributors.\n\n"
            f"{license_body}\n\n"
            "## Third-Party Software Notices\n\n"
            "This distribution bundles third-party open-source and binary components under their respective licenses, "
            "including OpenCorePkg 1.0.9 (BSD 3-Clause), Lilu 1.7.2 (BSD 3-Clause), DebugEnhancer 1.1.1 (BSD 3-Clause), "
            "T2TahoeFixup 1.2.0 (BSD 3-Clause), T2WLANInjector & T2WLANHashstore 1.2.0 (BSD 3-Clause), "
            "OpenSSL 3.1.3 (Apache-2.0), GNU Binutils 2.41 strings (GNU GPL v3.0-or-later), "
            "wxPython / wxWidgets (wxWindows Library Licence 3.1), and additional Python dependencies.\n\n"
            "Full verbatim third-party license texts are installed at "
            "`/Library/Application Support/Dortania/OpenCore-Patcher.app/Contents/Resources/THIRD-PARTY-NOTICES.txt` "
            f"and published in `THIRD-PARTY-NOTICES.txt` at {c.repo_link}.\n"
        )

    def generate(self) -> None:
        c = constants.Constants()

        if self._include_uninstaller:
            print("Generating OpenCore-Patcher-Uninstaller.pkg")
            tmp_uninstall = tempfile.NamedTemporaryFile(delete=False)
            with open(tmp_uninstall.name, "w") as handle:
                handle.write(GenerateScripts().uninstall())

            assert macos_pkg_builder.Packages(
                pkg_output="./dist/OpenCore-Patcher-Uninstaller.pkg",
                pkg_bundle_id="com.dortania.opencore-legacy-patcher-uninstaller",
                pkg_version=c.patcher_version,
                pkg_background="./ci_tooling/pkg_assets/PkgBackground-Uninstaller.png",
                pkg_preinstall_script=tmp_uninstall.name,
                pkg_as_distribution=True,
                pkg_title=f"{c.patcher_name} Uninstaller",
                pkg_welcome=self._generate_uninstaller_welcome(),
            ).build() is True

        print("Generating OpenCore-Patcher.pkg")
        tmp_pkg_preinstall = tempfile.NamedTemporaryFile(delete=False)
        tmp_pkg_postinstall = tempfile.NamedTemporaryFile(delete=False)
        with open(tmp_pkg_preinstall.name, "w") as handle:
            handle.write(GenerateScripts().preinstall_pkg())
        with open(tmp_pkg_postinstall.name, "w") as handle:
            handle.write(GenerateScripts().postinstall_pkg())

        assert macos_pkg_builder.Packages(
            pkg_output="./dist/OpenCore-Patcher.pkg",
            pkg_bundle_id="com.dortania.opencore-legacy-patcher",
            pkg_version=c.patcher_version,
            pkg_allow_relocation=False,
            pkg_as_distribution=True,
            pkg_background="./ci_tooling/pkg_assets/PkgBackground-Installer.png",
            pkg_preinstall_script=tmp_pkg_preinstall.name,
            pkg_postinstall_script=tmp_pkg_postinstall.name,
            pkg_file_structure=self._files,
            pkg_title=c.patcher_name,
            pkg_welcome=self._generate_installer_welcome(),
            pkg_license=self._generate_pkg_license(),
        ).build() is True
