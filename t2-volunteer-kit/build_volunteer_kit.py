#!/usr/bin/env python3
"""Generate T2 Mac volunteer capture kits and external-USB diagnostic OpenCore EFI bundles."""

import argparse
import plistlib
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from opencore_legacy_patcher import constants
from opencore_legacy_patcher.efi_builder import build


TARGET_MODELS = [
    "iMacPro1,1",
    "MacBookAir8,1",
    "MacBookAir8,2",
    "MacBookAir9,1",
    "MacBookPro15,1",
    "MacBookPro15,2",
    "MacBookPro15,3",
    "MacBookPro15,4",
    "MacBookPro16,3",
    "Macmini8,1",
]


def _copy_if_present(src: Path, dst: Path) -> None:
    if src.is_file():
        shutil.copy2(src, dst)


def _package_zip(source_dir: Path, zip_path: Path) -> None:
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for file_path in sorted(source_dir.rglob("*")):
            if file_path.is_dir():
                continue
            arcname = str(file_path.relative_to(source_dir))
            info = zipfile.ZipInfo.from_file(file_path, arcname=arcname)
            info.compress_type = zipfile.ZIP_DEFLATED
            mode = file_path.stat().st_mode & 0xFFFF
            info.external_attr = mode << 16
            archive.writestr(info, file_path.read_bytes())


def build_diagnostic_efis(out_dir: Path, models: list[str]) -> None:
    kit_dir = Path(__file__).resolve().parent
    collector = REPO_ROOT / "tools/diagnostics/Collect-OCLP-Diagnostics.command"
    readme = kit_dir / "README.md"

    if not collector.is_file():
        raise FileNotFoundError(f"Unified collector script not found: {collector}")

    out_dir.mkdir(parents=True, exist_ok=True)

    # Publish the standalone collector script alongside the native capture zip for curl/direct use.
    _copy_if_present(collector, out_dir / collector.name)

    with tempfile.TemporaryDirectory() as native_tmp:
        native_root = Path(native_tmp) / "T2-Native-Capture-Kit"
        native_root.mkdir()
        _copy_if_present(collector, native_root / collector.name)
        _copy_if_present(readme, native_root / readme.name)
        _package_zip(native_root.parent, out_dir / "T2-Native-Capture-Kit.zip")
    print(f"Built native capture kit: {out_dir / 'T2-Native-Capture-Kit.zip'}")

    cleanup_constants = constants.Constants()
    try:
        for model in models:
            shutil.rmtree(cleanup_constants.build_path, ignore_errors=True)
            c = constants.Constants()
            c.validate = True
            c.custom_model = model
            c.verbose_debug = True
            c.opencore_debug = True
            c.kext_debug = True
            c.kext_variant = "DEBUG"
            c.secure_status = False
            c.sip_status = True
            c.serial_settings = "None"
            c.nvram_write = False

            build.BuildOpenCore(model, c)
            config_plist = c.opencore_release_folder / "EFI/OC/config.plist"

            cfg = plistlib.load(config_plist.open("rb"))
            cfg["Misc"]["Boot"]["LauncherOption"] = "Disabled"
            cfg["UEFI"]["APFS"]["HideVerbose"] = False
            apple_nvram = cfg["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]
            boot_args_tokens = apple_nvram.get("boot-args", "").split()
            if "-no_compat_check" not in boot_args_tokens:
                boot_args_tokens.append("-no_compat_check")
            apple_nvram["boot-args"] = " ".join(boot_args_tokens)
            if model == "MacBookPro15,1":
                cfg["NVRAM"]["Add"].setdefault("FA4CE28D-B62F-4C99-9CC3-6815686E30F9", {})["gpu-power-prefs"] = b"\x01\x00\x00\x00"
            plistlib.dump(cfg, config_plist.open("wb"), sort_keys=False)

            result = subprocess.run(
                [c.ocvalidate_path, str(config_plist)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            if result.returncode != 0:
                raise RuntimeError(f"ocvalidate failed for {model}:\n{result.stdout}")

            cfg = plistlib.load(config_plist.open("rb"))
            if cfg["Misc"]["Debug"]["Target"] != 0x43:
                raise RuntimeError(f"Unexpected OpenCore Debug Target for {model}: {cfg['Misc']['Debug']['Target']}")
            if cfg["Misc"]["Boot"]["LauncherOption"] != "Disabled":
                raise RuntimeError(f"Unexpected LauncherOption for {model}: {cfg['Misc']['Boot']['LauncherOption']}")
            if cfg["NVRAM"]["WriteFlash"] is not False:
                raise RuntimeError(f"Expected WriteFlash=False for {model}")
            if cfg["UEFI"]["APFS"]["HideVerbose"] is not False:
                raise RuntimeError(f"Expected APFS HideVerbose=False for {model}")
            if model == "MacBookPro15,1":
                gpp = cfg["NVRAM"]["Add"].get("FA4CE28D-B62F-4C99-9CC3-6815686E30F9", {}).get("gpu-power-prefs")
                if gpp != b"\x01\x00\x00\x00":
                    raise RuntimeError(f"Missing gpu-power-prefs iGPU routing for {model}: {gpp!r}")
            final_boot_args = cfg["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"].get("boot-args", "").split()
            if "-no_compat_check" not in final_boot_args:
                raise RuntimeError(f"Missing -no_compat_check in boot-args for {model}")
            arv_patches = [
                p for p in cfg.get("Booter", {}).get("Patch", [])
                if p.get("Comment") == "Redirect T2 ARV root-hash manifest to x86legacyap" and p.get("Enabled") is True
            ]
            if not arv_patches:
                raise RuntimeError(f"Missing enabled T2 ARV x86legacyap Booter patch for {model}")

            asset_model = model.replace(",", ".")
            zip_name = f"{asset_model}-Diag-EFI.zip"
            with tempfile.TemporaryDirectory() as stage_tmp:
                bundle_root = Path(stage_tmp) / f"{asset_model}-Diag-EFI"
                bundle_root.mkdir()
                shutil.copytree(c.opencore_release_folder / "EFI", bundle_root / "EFI")
                _copy_if_present(collector, bundle_root / collector.name)
                _copy_if_present(readme, bundle_root / readme.name)
                _package_zip(bundle_root.parent, out_dir / zip_name)
            print(f"Built & validated: {out_dir / zip_name}")
    finally:
        shutil.rmtree(cleanup_constants.build_path, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent / "dist",
        help="Output directory for volunteer ZIP archives and collector script",
    )
    parser.add_argument(
        "--models",
        nargs="+",
        default=TARGET_MODELS,
        help="T2 SMBIOS identifiers to package",
    )
    args = parser.parse_args()
    build_diagnostic_efis(args.out, args.models)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
