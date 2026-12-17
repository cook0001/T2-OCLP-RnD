"""
disk_images.py: Generate payloads.dmg for OpenCore Legacy Patcher T2.
"""

import subprocess

from pathlib import Path

from opencore_legacy_patcher.support import dmg_compat, subprocess_wrapper


class GenerateDiskImages:

    def __init__(self, reset_dmg_cache: bool = False) -> None:
        self.reset_dmg_cache = reset_dmg_cache

    def _delete_extra_binaries(self) -> None:
        whitelist_folders = [
            "Config",
            "Drivers",
            "Icon",
            "Kexts",
            "OpenCore",
            "Tools",
        ]
        whitelist_files = []

        print("Deleting extra binaries...")
        for entry in Path("payloads").glob(pattern="*"):
            if entry.is_dir():
                if entry.name in whitelist_folders:
                    continue
                print(f"- Deleting {entry.name}")
                subprocess_wrapper.run_and_verify(["/bin/rm", "-rf", entry])
            else:
                if entry.name in whitelist_files:
                    continue
                print(f"- Deleting {entry.name}")
                subprocess_wrapper.run_and_verify(["/bin/rm", "-f", entry])

    @staticmethod
    def _payloads_dmg_is_stale(dmg_path: Path, payloads_dir: Path) -> bool:
        if not dmg_path.exists():
            return True
        if not payloads_dir.exists():
            return False

        dmg_mtime = dmg_path.lstat().st_mtime
        if payloads_dir.lstat().st_mtime > dmg_mtime:
            return True
        for entry in payloads_dir.rglob("*"):
            try:
                if entry.lstat().st_mtime > dmg_mtime:
                    return True
            except OSError:
                continue
        return False

    def _generate_payloads_dmg(self) -> None:
        """
        Generate encrypted payloads.dmg (password-protected so Apple's notarization
        service does not reject embedded kext archives).
        """
        dmg_path = Path("./payloads.dmg")
        if dmg_path.exists():
            is_stale = self._payloads_dmg_is_stale(dmg_path, Path("./payloads"))
            if self.reset_dmg_cache is False and not is_stale:
                print("- payloads.dmg already exists, skipping creation")
                if dmg_compat.ensure_legacy_dmg_keyblob(dmg_path):
                    print("- Re-wrapped payloads.dmg keyblob for macOS 12 and older compatibility")
                return

            if is_stale and self.reset_dmg_cache is False:
                print("- payloads.dmg is older than ./payloads, regenerating")
            else:
                print("- Removing old payloads.dmg")
            subprocess_wrapper.run_and_verify(
                ["/bin/rm", "-rf", str(dmg_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

        print("Generating DMG...")
        subprocess_wrapper.run_and_verify(
            [
                "/usr/bin/hdiutil", "create", "./payloads.dmg",
                "-megabytes", "32000",
                "-format", "UDZO", "-ov",
                "-volname", "OpenCore Patcher Resources (Base)",
                "-fs", "HFS+",
                "-layout", "NONE",
                "-srcfolder", "./payloads",
                "-passphrase", "password", "-encryption",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        if dmg_compat.ensure_legacy_dmg_keyblob(dmg_path):
            print("- Re-wrapped payloads.dmg keyblob for macOS 12 and older compatibility")

        print("DMG generation complete")

    def generate(self) -> None:
        self._delete_extra_binaries()
        self._generate_payloads_dmg()
