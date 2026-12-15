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
from opencore_legacy_patcher.datasets import model_array, t2_wifi_data
from opencore_legacy_patcher.efi_builder import build
from opencore_legacy_patcher.support import utilities


TARGET_MODELS = list(model_array.T2TahoeDroppedMacs)

_DEFAULT_CONSTANTS = constants.Constants()
DEFAULT_T2TAHOEFIXUP_ZIP = _DEFAULT_CONSTANTS.t2tahoefixup_path
DEFAULT_T2WLAN_INJECTOR_ZIP = _DEFAULT_CONSTANTS.t2wlan_injector_path
DEFAULT_T2WLAN_HASHSTORE_ZIP = _DEFAULT_CONSTANTS.t2wlan_hashstore_path
T2TAHOEFIXUP_LICENSE = Path(__file__).resolve().parent / "LICENSE-T2TahoeFixup.txt"
T2WLAN_LICENSE = Path(__file__).resolve().parent / "LICENSE-T2WLAN.txt"
EFI_THIRD_PARTY_NOTICES = Path(__file__).resolve().parent / "THIRD-PARTY-NOTICES-EFI.txt"


def _copy_if_present(src: Path, dst: Path) -> None:
    if src.is_file():
        shutil.copy2(src, dst)


def _extract_kext_zip(zip_path: Path, kexts_dir: Path, expected_kext: str) -> None:
    """Extract <expected_kext> from zip_path into kexts_dir cleanly."""
    target_dir = kexts_dir / expected_kext
    if target_dir.exists():
        shutil.rmtree(target_dir)
    found = False
    with zipfile.ZipFile(zip_path) as archive:
        for member in archive.infolist():
            if member.is_dir() or member.filename.startswith("__MACOSX/"):
                continue
            parts = Path(member.filename).parts
            if expected_kext not in parts:
                continue
            idx = parts.index(expected_kext)
            rel_parts = parts[idx:]
            if not rel_parts or any(p in ("..", "") for p in rel_parts):
                continue
            dst = kexts_dir.joinpath(*rel_parts)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(archive.read(member.filename))
            if len(rel_parts) >= 3 and rel_parts[1:3] == ("Contents", "MacOS"):
                dst.chmod(0o755)
            found = True
    if not found:
        raise RuntimeError(f"{expected_kext} not found inside {zip_path}")


def _add_boot_args(cfg: dict, extra_args: list[str]) -> None:
    apple_nvram = cfg["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]
    tokens = apple_nvram.get("boot-args", "").split()
    for arg in extra_args:
        if arg not in tokens:
            tokens.append(arg)
    apple_nvram["boot-args"] = " ".join(tokens)


def _apply_safe_diag_defaults(cfg: dict, model_label: str, extra_boot_args: list[str]) -> None:
    cfg["Misc"]["Boot"]["LauncherOption"] = "Disabled"
    cfg["Misc"]["Security"]["SecureBootModel"] = "Disabled"
    cfg["Misc"]["Security"]["DmgLoading"] = "Any"
    cfg["Misc"]["Security"]["ApECID"] = 0
    cfg["NVRAM"]["WriteFlash"] = False
    cfg["NVRAM"]["Add"].setdefault("4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102", {})["OCLP-Model"] = model_label
    cfg["UEFI"]["APFS"]["HideVerbose"] = False
    cfg["UEFI"]["ProtocolOverrides"]["DataHub"] = False
    cfg["PlatformInfo"]["Automatic"] = False
    cfg["PlatformInfo"]["UpdateDataHub"] = False
    cfg["PlatformInfo"]["UpdateSMBIOS"] = False
    cfg["PlatformInfo"]["UpdateNVRAM"] = False
    cfg["Kernel"]["Quirks"]["DisableIoMapper"] = False
    cfg["Kernel"]["Quirks"]["DisableIoMapperMapping"] = False
    _add_boot_args(cfg, extra_boot_args)


def _validate_t2_diag_config(
    ocvalidate_path: Path,
    config_plist: Path,
    label: str,
    expected_boot_args: list[str],
    *,
    require_gpu_prefs: bool = False,
    require_t2tf: bool = True,
    require_ios3xe: bool = False,
    require_t2_wifi: bool = False,
) -> None:
    result = subprocess.run(
        [str(ocvalidate_path), str(config_plist)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ocvalidate failed for {label}:\n{result.stdout}")

    cfg = plistlib.load(config_plist.open("rb"))
    if cfg["Misc"]["Debug"]["Target"] != 0x43:
        raise RuntimeError(f"Unexpected OpenCore Debug Target for {label}: {cfg['Misc']['Debug']['Target']}")
    if cfg["Misc"]["Boot"]["LauncherOption"] != "Disabled":
        raise RuntimeError(f"Unexpected LauncherOption for {label}: {cfg['Misc']['Boot']['LauncherOption']}")
    if cfg["NVRAM"]["WriteFlash"] is not False:
        raise RuntimeError(f"Expected WriteFlash=False for {label}")
    if cfg["UEFI"]["APFS"]["HideVerbose"] is not False:
        raise RuntimeError(f"Expected APFS HideVerbose=False for {label}")
    if cfg["UEFI"]["AppleInput"].get("SimpleTextInputEx") != "Disabled":
        raise RuntimeError(f"Expected AppleInput SimpleTextInputEx=Disabled for {label}")
    if cfg["UEFI"]["ProtocolOverrides"]["DataHub"] is not False:
        raise RuntimeError(f"Expected UEFI ProtocolOverrides DataHub=False for {label}")
    if cfg["PlatformInfo"]["UpdateDataHub"] is not False:
        raise RuntimeError(f"Expected PlatformInfo UpdateDataHub=False for {label}")
    if cfg["PlatformInfo"]["UpdateSMBIOS"] is not False:
        raise RuntimeError(f"Expected PlatformInfo UpdateSMBIOS=False for {label}")
    if cfg["PlatformInfo"]["Automatic"] is not False:
        raise RuntimeError(f"Expected PlatformInfo Automatic=False for {label}")
    if cfg["Misc"]["Security"]["SecureBootModel"] != "Disabled":
        raise RuntimeError(f"Expected SecureBootModel=Disabled for {label}: {cfg['Misc']['Security']['SecureBootModel']}")
    if cfg["Kernel"]["Quirks"]["DisableIoMapper"] is not False:
        raise RuntimeError(f"Expected DisableIoMapper=False for {label}")
    if cfg["Kernel"]["Quirks"]["DisableIoMapperMapping"] is not False:
        raise RuntimeError(f"Expected DisableIoMapperMapping=False for {label}")
    for guid_entries in cfg["NVRAM"].get("Add", {}).values():
        if isinstance(guid_entries, dict) and "BridgeOSHardwareModel" in guid_entries:
            raise RuntimeError(f"Unexpected read-only BridgeOSHardwareModel NVRAM write in {label}")

    if require_gpu_prefs:
        gpp = cfg["NVRAM"]["Add"].get("FA4CE28D-B62F-4C99-9CC3-6815686E30F9", {}).get("gpu-power-prefs")
        if gpp != b"\x01\x00\x00\x00":
            raise RuntimeError(f"Missing gpu-power-prefs iGPU routing for {label}: {gpp!r}")

    final_boot_args = cfg["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"].get("boot-args", "").split()
    for arg in expected_boot_args:
        if arg not in final_boot_args:
            raise RuntimeError(f"Missing {arg} in boot-args for {label}")
    for forbidden in ("igfxonln=1", "agdpmod=vit9696", "agdpmod=pikera", "aks-endpoint=0"):
        if forbidden in final_boot_args:
            raise RuntimeError(f"Forbidden T2 boot-arg {forbidden} present in {label}")
    for arg in final_boot_args:
        if arg.startswith("debug="):
            raw_val = arg.split("=", 1)[1]
            try:
                debug_val = int(raw_val, 0)
            except ValueError:
                debug_val = 1
            if debug_val != 0 and (debug_val & 0x100000) == 0:
                raise RuntimeError(f"Panic-halting {arg} without DB_REBOOT_ALWAYS (0x100000) in {label}")

    arv_patches = [
        p for p in cfg.get("Booter", {}).get("Patch", [])
        if p.get("Comment") == "Redirect T2 ARV root-hash manifest to x86legacyap" and p.get("Enabled") is True
    ]
    if not arv_patches:
        raise RuntimeError(f"Missing enabled T2 ARV x86legacyap Booter patch for {label}")

    kernel_add = cfg.get("Kernel", {}).get("Add", [])
    enabled_paths = [k.get("BundlePath") for k in kernel_add if k.get("Enabled") is True]
    if "RestrictEvents.kext" in enabled_paths:
        raise RuntimeError(f"RestrictEvents.kext must not be enabled on T2 in {label}")
    if "WhateverGreen.kext" in enabled_paths:
        raise RuntimeError(f"WhateverGreen.kext must not be enabled on authentic-SMBIOS T2 in {label}")

    if require_t2tf:
        if "Lilu.kext" not in enabled_paths or "T2TahoeFixup.kext" not in enabled_paths:
            raise RuntimeError(f"Lilu.kext and T2TahoeFixup.kext must both be enabled in {label}")
        if enabled_paths.index("Lilu.kext") >= enabled_paths.index("T2TahoeFixup.kext"):
            raise RuntimeError(f"Lilu.kext must precede T2TahoeFixup.kext in {label}")
        t2tf_entries = [k for k in kernel_add if k.get("BundlePath") == "T2TahoeFixup.kext"]
        if (
            len(t2tf_entries) != 1
            or t2tf_entries[0].get("Arch") != "x86_64"
            or t2tf_entries[0].get("MinKernel") != "25.0.0"
        ):
            raise RuntimeError(f"Invalid T2TahoeFixup.kext Kernel->Add entry in {label}: {t2tf_entries!r}")

    if require_ios3xe:
        ios3xe_entries = [k for k in kernel_add if k.get("BundlePath") == "IOS3XeFamily.kext"]
        if not ios3xe_entries or ios3xe_entries[0].get("Enabled") is not True:
            raise RuntimeError(f"Expected IOS3XeFamily.kext Enabled=True in {label}")

    if require_t2_wifi:
        for bundle in ("T2WLANInjector.kext", "T2WLANHashstore.kext"):
            matches = [k for k in kernel_add if k.get("BundlePath") == bundle]
            if len(matches) != 1 or matches[0].get("Enabled") is not True or matches[0].get("MinKernel") != "25.0.0":
                raise RuntimeError(f"Expected {bundle} Enabled=True MinKernel=25.0.0 in {label}: {matches!r}")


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


def build_tahoe_test_efi(
    out_dir: Path,
    t2tahoefixup_zip: Path,
    readme: Path,
    *,
    t2wlan_injector_zip: Path = DEFAULT_T2WLAN_INJECTOR_ZIP,
    t2wlan_hashstore_zip: Path = DEFAULT_T2WLAN_HASHSTORE_ZIP,
) -> None:
    for required in (t2tahoefixup_zip, t2wlan_injector_zip, t2wlan_hashstore_zip):
        if not required.is_file():
            raise FileNotFoundError(f"Required T2 kext archive not found: {required}")

    with zipfile.ZipFile(t2tahoefixup_zip) as archive:
        info = plistlib.loads(archive.read("T2TahoeFixup.kext/Contents/Info.plist"))
        t2tf_version = str(info.get("CFBundleVersion") or "")
        if not t2tf_version:
            raise RuntimeError(f"Missing CFBundleVersion in {t2tahoefixup_zip}")

    ios3xe_zips = sorted((REPO_ROOT / "payloads/Kexts/Misc").glob("IOS3XeFamily-v*.zip"))
    if not ios3xe_zips:
        raise FileNotFoundError("Missing IOS3XeFamily-v*.zip under payloads/Kexts/Misc")

    cleanup_constants = constants.Constants()
    shutil.rmtree(cleanup_constants.build_path, ignore_errors=True)
    try:
        c = constants.Constants()
        c.validate = True
        c.custom_model = "Macmini8,1"
        c.verbose_debug = True
        c.opencore_debug = True
        c.kext_debug = True
        c.kext_variant = "DEBUG"
        c.secure_status = False
        c.sip_status = True
        c.serial_settings = "None"
        c.nvram_write = False

        build.BuildOpenCore("Macmini8,1", c)
        efi_dir = c.opencore_release_folder / "EFI"
        kexts_dir = efi_dir / "OC/Kexts"
        config_plist = efi_dir / "OC/config.plist"

        _extract_kext_zip(t2tahoefixup_zip, kexts_dir, "T2TahoeFixup.kext")
        _extract_kext_zip(t2wlan_injector_zip, kexts_dir, "T2WLANInjector.kext")
        _extract_kext_zip(t2wlan_hashstore_zip, kexts_dir, "T2WLANHashstore.kext")
        _extract_kext_zip(ios3xe_zips[-1], kexts_dir, "IOS3XeFamily.kext")

        cfg = plistlib.load(config_plist.open("rb"))
        _apply_safe_diag_defaults(cfg, "T2-Tahoe-Test", ["-no_compat_check", "msgbuf=1048576", "-t2dbg"])

        optional_entries = [
            {
                "Arch": "x86_64",
                "BundlePath": "IOS3XeFamily.kext",
                "Comment": "Restore S1X/S3X drive support for iMacPro1,1",
                "Enabled": False,
                "ExecutablePath": "Contents/MacOS/IOS3XeFamily",
                "MaxKernel": "",
                "MinKernel": "23.0.0",
                "PlistPath": "Contents/Info.plist",
            },
            {
                "Arch": "x86_64",
                "BundlePath": "T2WLANInjector.kext",
                "Comment": "SSV-safe T2 BCM4355 / BCM4377b Wi-Fi PCI matching",
                "Enabled": False,
                "ExecutablePath": "",
                "MaxKernel": "",
                "MinKernel": "25.0.0",
                "PlistPath": "Contents/Info.plist",
            },
            {
                "Arch": "x86_64",
                "BundlePath": "T2WLANHashstore.kext",
                "Comment": "SSV-safe T2 BCM4355 / BCM4377b Wi-Fi SHA-256 hashstore",
                "Enabled": False,
                "ExecutablePath": "Contents/MacOS/T2WLANHashstore",
                "MaxKernel": "",
                "MinKernel": "25.0.0",
                "PlistPath": "Contents/Info.plist",
            },
        ]
        existing_bundles = {k.get("BundlePath") for k in cfg["Kernel"]["Add"]}
        for entry in optional_entries:
            if entry["BundlePath"] not in existing_bundles:
                cfg["Kernel"]["Add"].append(entry)
        plistlib.dump(cfg, config_plist.open("wb"), sort_keys=False)

        with tempfile.TemporaryDirectory() as stage_tmp:
            bundle_root = Path(stage_tmp) / "T2-Tahoe-Test-EFI"
            bundle_root.mkdir()
            shutil.copytree(efi_dir, bundle_root / "EFI")
            overrides_dir = bundle_root / "Model-Overrides"
            overrides_dir.mkdir()

            mbp151_cfg = plistlib.loads(plistlib.dumps(cfg, sort_keys=False))
            mbp151_cfg["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"]["OCLP-Model"] = "MacBookPro15,1"
            mbp151_cfg["NVRAM"]["Add"].setdefault("FA4CE28D-B62F-4C99-9CC3-6815686E30F9", {})[
                "gpu-power-prefs"
            ] = b"\x01\x00\x00\x00"
            mbp151_plist = overrides_dir / "MacBookPro15.1-config.plist"
            plistlib.dump(mbp151_cfg, mbp151_plist.open("wb"), sort_keys=False)

            imacpro_cfg = plistlib.loads(plistlib.dumps(cfg, sort_keys=False))
            imacpro_cfg["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"]["OCLP-Model"] = "iMacPro1,1"
            for k in imacpro_cfg["Kernel"]["Add"]:
                if k.get("BundlePath") == "IOS3XeFamily.kext":
                    k["Enabled"] = True
            imacpro_plist = overrides_dir / "iMacPro1.1-config.plist"
            plistlib.dump(imacpro_cfg, imacpro_plist.open("wb"), sort_keys=False)

            mba8_cfg = plistlib.loads(plistlib.dumps(cfg, sort_keys=False))
            mba8_cfg["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"]["OCLP-Model"] = "MacBookAir8,1"
            for k in mba8_cfg["Kernel"]["Add"]:
                if k.get("BundlePath") in ("T2WLANInjector.kext", "T2WLANHashstore.kext"):
                    k["Enabled"] = True
            mba8_plist = overrides_dir / "MacBookAir8.x-config.plist"
            plistlib.dump(mba8_cfg, mba8_plist.open("wb"), sort_keys=False)

            bcm4377b_cfg = plistlib.loads(plistlib.dumps(mba8_cfg, sort_keys=False))
            bcm4377b_cfg["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"]["OCLP-Model"] = "MacBookAir9,1"
            bcm4377b_plist = overrides_dir / "BCM4377b-config.plist"
            plistlib.dump(bcm4377b_cfg, bcm4377b_plist.open("wb"), sort_keys=False)

            expected_args = ["-no_compat_check", "msgbuf=1048576", "-t2dbg"]
            _validate_t2_diag_config(
                c.ocvalidate_path,
                bundle_root / "EFI/OC/config.plist",
                "T2-Tahoe-Test default",
                expected_args,
                require_t2tf=True,
            )
            _validate_t2_diag_config(
                c.ocvalidate_path,
                mbp151_plist,
                "T2-Tahoe-Test MacBookPro15,1 override",
                expected_args,
                require_gpu_prefs=True,
                require_t2tf=True,
            )
            _validate_t2_diag_config(
                c.ocvalidate_path,
                imacpro_plist,
                "T2-Tahoe-Test iMacPro1,1 override",
                expected_args,
                require_t2tf=True,
                require_ios3xe=True,
            )
            _validate_t2_diag_config(
                c.ocvalidate_path,
                mba8_plist,
                "T2-Tahoe-Test MacBookAir8,x override",
                expected_args,
                require_t2tf=True,
                require_t2_wifi=True,
            )
            _validate_t2_diag_config(
                c.ocvalidate_path,
                bcm4377b_plist,
                "T2-Tahoe-Test BCM4377b override",
                expected_args,
                require_t2tf=True,
                require_t2_wifi=True,
            )

            _copy_if_present(EFI_THIRD_PARTY_NOTICES, bundle_root / "THIRD-PARTY-NOTICES.txt")
            _copy_if_present(T2TAHOEFIXUP_LICENSE, bundle_root / T2TAHOEFIXUP_LICENSE.name)
            _copy_if_present(T2WLAN_LICENSE, bundle_root / T2WLAN_LICENSE.name)
            _copy_if_present(readme, bundle_root / readme.name)
            zip_out = out_dir / "T2-Tahoe-Test-EFI.zip"
            _package_zip(bundle_root.parent, zip_out)
        print(f"Built & validated T2TahoeFixup {t2tf_version} test EFI: {zip_out}")
    finally:
        shutil.rmtree(cleanup_constants.build_path, ignore_errors=True)


def build_diagnostic_efis(
    out_dir: Path,
    models: list[str],
    *,
    t2tahoefixup_zip: Path = DEFAULT_T2TAHOEFIXUP_ZIP,
    include_tahoe_test_efi: bool = True,
) -> None:
    kit_dir = Path(__file__).resolve().parent
    readme = kit_dir / "README.md"

    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in list(out_dir.glob("*.zip")) + list(out_dir.glob("*.command")):
        stale.unlink()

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
            _apply_safe_diag_defaults(cfg, model, ["-no_compat_check", "msgbuf=1048576"])
            if model == "MacBookPro15,1":
                cfg["NVRAM"]["Add"].setdefault("FA4CE28D-B62F-4C99-9CC3-6815686E30F9", {})["gpu-power-prefs"] = b"\x01\x00\x00\x00"
            plistlib.dump(cfg, config_plist.open("wb"), sort_keys=False)

            _validate_t2_diag_config(
                c.ocvalidate_path,
                config_plist,
                model,
                ["-no_compat_check", "msgbuf=1048576"],
                require_gpu_prefs=(model == "MacBookPro15,1"),
                require_t2tf=True,
                require_t2_wifi=(model in t2_wifi_data.T2_DROPPED_WIFI_VERIFIED_MODELS),
            )

            asset_model = model.replace(",", ".")
            zip_name = f"{asset_model}-Diag-EFI.zip"
            with tempfile.TemporaryDirectory() as stage_tmp:
                bundle_root = Path(stage_tmp) / f"{asset_model}-Diag-EFI"
                bundle_root.mkdir()
                shutil.copytree(c.opencore_release_folder / "EFI", bundle_root / "EFI")
                _copy_if_present(EFI_THIRD_PARTY_NOTICES, bundle_root / "THIRD-PARTY-NOTICES.txt")
                _copy_if_present(T2TAHOEFIXUP_LICENSE, bundle_root / T2TAHOEFIXUP_LICENSE.name)
                if model in t2_wifi_data.T2_DROPPED_WIFI_VERIFIED_MODELS:
                    _copy_if_present(T2WLAN_LICENSE, bundle_root / T2WLAN_LICENSE.name)
                _copy_if_present(readme, bundle_root / readme.name)
                _package_zip(bundle_root.parent, out_dir / zip_name)
            print(f"Built & validated: {out_dir / zip_name}")
    finally:
        shutil.rmtree(cleanup_constants.build_path, ignore_errors=True)

    if include_tahoe_test_efi:
        build_tahoe_test_efi(out_dir, t2tahoefixup_zip, readme)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parent / "dist",
        help="Output directory for volunteer ZIP archives",
    )
    parser.add_argument(
        "--models",
        nargs="+",
        default=TARGET_MODELS,
        help="T2 SMBIOS identifiers to package",
    )
    parser.add_argument(
        "--t2tahoefixup-zip",
        type=Path,
        default=DEFAULT_T2TAHOEFIXUP_ZIP,
        help="Path to T2TahoeFixup Release zip for T2-Tahoe-Test-EFI.zip",
    )
    parser.add_argument(
        "--skip-tahoe-test-efi",
        action="store_true",
        help="Skip building T2-Tahoe-Test-EFI.zip",
    )
    args = parser.parse_args()
    utilities.disable_cls()
    build_diagnostic_efis(
        args.out,
        args.models,
        t2tahoefixup_zip=args.t2tahoefixup_zip,
        include_tahoe_test_efi=not args.skip_tahoe_test_efi,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
