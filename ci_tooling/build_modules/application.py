import sys
import time
import plistlib
import subprocess

from pathlib import Path

from opencore_legacy_patcher.volume import generate_copy_arguments
from opencore_legacy_patcher.support import subprocess_wrapper


def _patch_min_macosx_load_command(binary_path: Path) -> None:
    """
    Patch LC_VERSION_MIN_MACOSX in Load Command from 10.13 (0xA0D) to 10.10 (0xA0A).
    """
    print(f"Patching LC_VERSION_MIN_MACOSX ({binary_path.name})")
    data = binary_path.read_bytes()
    data = data.replace(b"\x00\x0D\x0A\x00", b"\x00\x0A\x0A\x00", 1)
    binary_path.write_bytes(data)


class GenerateApplication:
    """
    Generate OpenCore-Patcher.app bundle.
    """

    def __init__(
        self,
        reset_pyinstaller_cache: bool = False,
        git_branch: str = None,
        git_commit_url: str = None,
        git_commit_date: str = None,
        analytics_key: str = None,
        analytics_endpoint: str = None,
        output_dir: Path = Path("./dist"),
    ) -> None:
        self._pyinstaller = [sys.executable, "-m", "PyInstaller"]
        self._output_dir = Path(output_dir)
        self._application_output = self._output_dir / "OpenCore-Patcher.app"
        self._reset_pyinstaller_cache = reset_pyinstaller_cache

        self._git_branch = git_branch
        self._git_commit_url = git_commit_url
        self._git_commit_date = git_commit_date

        self._analytics_key = analytics_key
        self._analytics_endpoint = analytics_endpoint

    def _generate_application(self) -> None:
        self._output_dir.mkdir(parents=True, exist_ok=True)
        if self._application_output.exists():
            subprocess_wrapper.run_and_verify(["/bin/rm", "-rf", self._application_output], stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        print(f"Generating OpenCore-Patcher.app -> {self._application_output}")
        args = self._pyinstaller + ["./OpenCore-Patcher-GUI.spec", "--noconfirm", "--distpath", str(self._output_dir)]
        if self._reset_pyinstaller_cache:
            args.append("--clean")

        subprocess_wrapper.run_and_verify(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def _embed_analytics_key(self) -> None:
        target = Path("./opencore_legacy_patcher/support/analytics_handler.py")
        if not all([self._analytics_key, self._analytics_endpoint]):
            print("Analytics key or endpoint not provided, skipping embedding")
            return

        print("Embedding analytics data")
        if not target.exists():
            raise FileNotFoundError("analytics_handler.py not found")

        lines = target.read_text(encoding="utf-8").splitlines(keepends=True)
        for i, line in enumerate(lines):
            if line.startswith("SITE_KEY:         str = "):
                lines[i] = f'SITE_KEY:         str = "{self._analytics_key}"\n'
            elif line.startswith("ANALYTICS_SERVER: str = "):
                lines[i] = f'ANALYTICS_SERVER: str = "{self._analytics_endpoint}"\n'
        target.write_text("".join(lines), encoding="utf-8")

    def _remove_analytics_key(self) -> None:
        target = Path("./opencore_legacy_patcher/support/analytics_handler.py")
        if not all([self._analytics_key, self._analytics_endpoint]):
            return

        print("Removing analytics data")
        if not target.exists():
            raise FileNotFoundError("analytics_handler.py not found")

        lines = target.read_text(encoding="utf-8").splitlines(keepends=True)
        for i, line in enumerate(lines):
            if line.startswith("SITE_KEY:         str = "):
                lines[i] = 'SITE_KEY:         str = ""\n'
            elif line.startswith("ANALYTICS_SERVER: str = "):
                lines[i] = 'ANALYTICS_SERVER: str = ""\n'
        target.write_text("".join(lines), encoding="utf-8")

    def _patch_load_command(self) -> None:
        binary = self._application_output / "Contents" / "MacOS" / "OpenCore-Patcher"
        _patch_min_macosx_load_command(binary)

    def _patch_sdk_version(self) -> None:
        binary = self._application_output / "Contents" / "MacOS" / "OpenCore-Patcher"
        find_bytes = b"\x00\x01\x0C\x00"
        replace_bytes = b"\x00\x00\x1A\x00"

        print("Patching LC_BUILD_VERSION")
        data = binary.read_bytes().replace(find_bytes, replace_bytes)
        binary.write_bytes(data)

    def _embed_git_data(self) -> None:
        info_plist = self._application_output / "Contents" / "Info.plist"
        git_branch = self._git_branch or "Built from source"
        git_commit = self._git_commit_url or ""
        git_commit_date = self._git_commit_date or time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())

        print("Embedding git metadata")
        with info_plist.open("rb") as handle:
            plist_data = plistlib.load(handle)

        plist_data["Github"] = {
            "Branch": git_branch,
            "Commit URL": git_commit,
            "Commit Date": git_commit_date,
        }

        with info_plist.open("wb") as handle:
            plistlib.dump(plist_data, handle, sort_keys=True)

    def _embed_resources(self) -> None:
        print("Embedding resources")
        for file in Path("payloads/Icon/AppIcons").glob("*.icns"):
            subprocess_wrapper.run_and_verify(
                generate_copy_arguments(str(file), self._application_output / "Contents" / "Resources/"),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

        subprocess_wrapper.run_and_verify(
            generate_copy_arguments("payloads/Icon/AppIcons/Assets.car", self._application_output / "Contents/Resources/"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        for notice_file in ("LICENSE.txt", "THIRD-PARTY-NOTICES.txt"):
            src_notice = Path(notice_file)
            if src_notice.is_file():
                subprocess_wrapper.run_and_verify(
                    generate_copy_arguments(str(src_notice), self._application_output / "Contents/Resources/"),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )

    def generate(self) -> None:
        self._embed_analytics_key()
        self._generate_application()
        self._remove_analytics_key()

        self._patch_load_command()
        if not self._git_branch or not self._git_branch.startswith("refs/tags"):
            self._patch_sdk_version()
        self._embed_git_data()
        self._embed_resources()
