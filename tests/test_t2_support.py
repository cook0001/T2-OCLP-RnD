"""Unit tests for OpenCore Legacy Patcher T2 (Tahoe-dropped T2 Macs, SSV-safe Wi-Fi, pre-flight, GUI, and packaging)."""

from __future__ import annotations

import argparse
import hashlib
import plistlib
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

try:
    from tests._linux_stubs import install_linux_stubs_if_needed, install_wx_stubs_if_needed
except ModuleNotFoundError:
    from _linux_stubs import install_linux_stubs_if_needed, install_wx_stubs_if_needed

install_linux_stubs_if_needed(include_packaging_stubs=True)
install_wx_stubs_if_needed()

from opencore_legacy_patcher import constants
from opencore_legacy_patcher.datasets import example_data, model_array, t2_wifi_data
from opencore_legacy_patcher.detections import device_probe
from opencore_legacy_patcher.efi_builder import build, misc, support as build_support
from opencore_legacy_patcher.support import arguments, defaults, install, t2_preflight, t2_wifi_firmware, utilities
from opencore_legacy_patcher.wx_gui import gui_build, gui_settings, gui_support, gui_t2_tools

REPO_ROOT = Path(__file__).resolve().parent.parent
APPLE_NVRAM_GUID = "7C436110-AB2A-4BBB-A880-FE41995C9F82"
DROPPED_WIFI_MODELS = frozenset({
    "MacBookAir8,1",
    "MacBookAir8,2",
    "MacBookAir9,1",
    "MacBookPro15,4",
    "MacBookPro16,3",
})


def _build_efi_for_test(
    model: str,
    *,
    custom_model: str | None = None,
    computer=None,
    kext_debug: bool = False,
    dgpu_switch: bool | None = None,
) -> tuple[dict, Path, tempfile.TemporaryDirectory]:
    tmp = tempfile.TemporaryDirectory(prefix="oclp-t2-test-")
    c = constants.Constants()
    c.validate = True
    c.current_path = Path(tmp.name)
    c.custom_model = custom_model
    c.computer = computer or example_data.Macmini.Macmini81_Stock
    defaults.GenerateDefaults(model, custom_model is None, c, ignore_settings_file=True)
    if kext_debug:
        c.kext_debug = True
        c.kext_variant = "DEBUG"
    if dgpu_switch is not None:
        c.dGPU_switch = dgpu_switch

    utilities.disable_cls()
    build.BuildOpenCore(model, c)
    plist_path = c.plist_path
    cfg = plistlib.loads(plist_path.read_bytes())
    return cfg, plist_path, tmp


class T2ModelAndDefaultsTests(unittest.TestCase):
    def test_t2_model_lists_and_strict_dropped_t2_membership(self) -> None:
        self.assertEqual(len(model_array.T2Macs), 16)
        self.assertEqual(len(model_array.T2TahoeDroppedMacs), 10)
        self.assertEqual(len(model_array.T2NativeTahoeMacs), 6)
        self.assertEqual(model_array.SupportedSMBIOS, model_array.T2TahoeDroppedMacs)
        self.assertEqual(
            set(model_array.T2TahoeDroppedMacs) | set(model_array.T2NativeTahoeMacs),
            set(model_array.T2Macs),
        )

        for model in model_array.T2TahoeDroppedMacs:
            self.assertTrue(utilities.is_t2_mac(model))
            self.assertTrue(utilities.is_unsupported_t2_mac(model))
            self.assertNotIn(model, model_array.T2NativeTahoeMacs)

        for native_t2 in model_array.T2NativeTahoeMacs:
            self.assertTrue(utilities.is_t2_mac(native_t2))
            self.assertFalse(utilities.is_unsupported_t2_mac(native_t2))
            self.assertNotIn(native_t2, model_array.SupportedSMBIOS)

        for non_t2 in ("iMac19,1", "MacPro6,1", "MacBookPro14,3", "Mac15,3"):
            self.assertFalse(utilities.is_t2_mac(non_t2))
            self.assertFalse(utilities.is_unsupported_t2_mac(non_t2))
            self.assertNotIn(non_t2, model_array.SupportedSMBIOS)

    def test_defaults_reset_t2_options_cleanly(self) -> None:
        for model in model_array.T2TahoeDroppedMacs:
            c = constants.Constants()
            c.custom_model = model
            c.kext_debug = True
            c.kext_variant = "DEBUG"
            c.dGPU_switch = True
            defaults.GenerateDefaults(model, False, c, ignore_settings_file=True)
            self.assertFalse(c.kext_debug)
            self.assertEqual(c.kext_variant, "RELEASE")
            self.assertFalse(c.dGPU_switch)
            self.assertTrue(c.showpicker)
            self.assertTrue(c.nvram_write)
            self.assertTrue(c.apfs_trim_timeout)

    def test_strict_dropped_t2_gating_blocks_non_t2_and_native_t2(self) -> None:
        blocked_models = (
            "iMac19,1",
            "MacPro6,1",
            "MacBookPro14,1",
            "Mac15,3",
            *model_array.T2NativeTahoeMacs,
        )

        # 1) BuildOpenCore rejects all non-dropped models
        for bad_model in blocked_models:
            with tempfile.TemporaryDirectory() as tmp:
                c = constants.Constants()
                c.current_path = Path(tmp)
                c.custom_model = bad_model
                with self.assertRaises(ValueError) as ctx:
                    build.BuildOpenCore(bad_model, c)
                self.assertIn(bad_model, str(ctx.exception))

        # 2) CLI --build rejects both non-T2 and native Tahoe T2 models
        for bad_model in ("iMac19,1", "iMac20,1", "MacBookPro16,1"):
            cli_c = constants.Constants()
            cli_c.computer = types.SimpleNamespace(real_model="Mac15,3")
            build_args = argparse.Namespace(
                validate=False,
                t2_preflight=False,
                stage_t2_wifi=False,
                build=True,
                model=bad_model,
                verbose=False,
                debug_oc=False,
                debug_kext=False,
                hide_picker=False,
                vault=False,
            )
            with self.assertRaises(SystemExit) as exit_ctx:
                arguments.arguments(cli_c, parsed_args=build_args)
            self.assertEqual(exit_ctx.exception.code, 1)

        # 3) CLI --t2_preflight rejects native Tahoe T2 and non-T2 hosts
        for bad_host in ("iMac19,1", "iMac20,1", "Mac15,3"):
            cli_c = constants.Constants()
            cli_c.computer = types.SimpleNamespace(real_model=bad_host)
            pf_args = argparse.Namespace(validate=False, t2_preflight=True, stage_t2_wifi=False, build=False)
            with self.assertRaises(SystemExit) as exit_ctx:
                arguments.arguments(cli_c, parsed_args=pf_args)
            self.assertEqual(exit_ctx.exception.code, 1)

        # 4) GUI host_can_build blocks non-dropped host builds but allows external builds targeting dropped T2 Macs
        gui_c = constants.Constants()
        for host_model, has_t2 in (("Mac15,3", False), ("iMac19,1", False), ("iMac20,1", True), ("MacPro7,1", True)):
            gui_c.computer = types.SimpleNamespace(real_model=host_model, t2_chip=has_t2)
            gui_c.custom_model = None
            self.assertFalse(gui_support.CheckProperties(gui_c).host_can_build())

            gui_c.custom_model = "MacBookAir8,1"
            self.assertTrue(gui_support.CheckProperties(gui_c).host_can_build())

            gui_c.custom_model = "iMac20,1"
            self.assertFalse(gui_support.CheckProperties(gui_c).host_can_build())

            gui_c.custom_model = "iMac19,1"
            self.assertFalse(gui_support.CheckProperties(gui_c).host_can_build())

        gui_c.custom_model = None
        gui_c.computer = types.SimpleNamespace(real_model="Macmini8,1", t2_chip=True)
        self.assertTrue(gui_support.CheckProperties(gui_c).host_can_build())


class T2EFIBuilderTests(unittest.TestCase):
    def test_all_10_dropped_t2_models_invariants_and_ocvalidate(self) -> None:
        for model in model_array.T2TahoeDroppedMacs:
            cfg, plist_path, tmp = _build_efi_for_test(model, custom_model=model)
            try:
                if sys.platform == "darwin":
                    proc = subprocess.run(
                        [str(constants.Constants().ocvalidate_path), str(plist_path)],
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(
                        proc.returncode,
                        0,
                        msg=f"ocvalidate failed for {model}:\n{proc.stdout}{proc.stderr}",
                    )

                # Core T2 security, Booter, IOMMU, SMBIOS, and DataHub invariants
                self.assertEqual(cfg["Misc"]["Security"]["SecureBootModel"], "Disabled")
                self.assertEqual(cfg["Misc"]["Security"]["DmgLoading"], "Any")
                self.assertEqual(cfg["Misc"]["Security"]["ApECID"], 0)
                self.assertTrue(cfg["Booter"]["Quirks"]["ProtectSecureBoot"])
                self.assertFalse(cfg["Booter"]["Quirks"]["ForceBooterSignature"])
                self.assertEqual(cfg["Misc"]["Boot"]["HibernateMode"], "None")
                self.assertFalse(cfg["Misc"]["Boot"]["HibernateSkipsPicker"])
                self.assertFalse(cfg["Booter"]["Quirks"]["SignalAppleOS"])
                self.assertFalse(cfg["Kernel"]["Quirks"]["DisableIoMapper"])
                self.assertFalse(cfg["Kernel"]["Quirks"]["DisableIoMapperMapping"])
                self.assertFalse(cfg["Kernel"]["Quirks"]["CustomSMBIOSGuid"])
                self.assertFalse(cfg["PlatformInfo"]["Automatic"])
                self.assertFalse(cfg["PlatformInfo"]["UpdateSMBIOS"])
                self.assertFalse(cfg["PlatformInfo"]["UpdateDataHub"])
                self.assertFalse(cfg["PlatformInfo"]["UpdateNVRAM"])
                self.assertFalse(cfg["UEFI"]["ProtocolOverrides"]["DataHub"])
                self.assertEqual(cfg["UEFI"]["AppleInput"]["SimpleTextInputEx"], "Disabled")

                # Booter patches
                enabled_booter_patches = {p["Comment"] for p in cfg["Booter"]["Patch"] if p.get("Enabled")}
                self.assertIn("Skip Board ID check", enabled_booter_patches)
                self.assertIn("Patch SkipLogo", enabled_booter_patches)
                self.assertIn("Redirect T2 ARV root-hash manifest to x86legacyap", enabled_booter_patches)

                # UEFI Drivers & iMacPro1,1 5K Dual DisplayPort chainloader (diags.efi -> boot.efi)
                enabled_drivers = {d["Path"] for d in cfg["UEFI"]["Drivers"] if d.get("Enabled")}
                self.assertIn("apfs_aligned.efi", enabled_drivers)
                release_root = plist_path.parents[2]
                expected_bv = bytes.fromhex(
                    "010100000f000000100000000000000000000000000000000000000000000000"
                )
                self.assertEqual(build.T2_BRIDGE_VERSION_BIN, expected_bv)
                self.assertEqual(
                    (release_root / "System/Library/CoreServices/BridgeVersion.bin").read_bytes(),
                    expected_bv,
                )
                self.assertEqual((release_root / "EFI/OC/BridgeVersion.bin").read_bytes(), expected_bv)
                if model == "iMacPro1,1":
                    self.assertEqual(cfg["Misc"]["Boot"]["LauncherPath"], "\\boot.efi")
                    self.assertTrue((release_root / "boot.efi").is_file())
                    self.assertEqual((release_root / "BridgeVersion.bin").read_bytes(), expected_bv)
                    self.assertTrue(
                        (release_root / "System/Library/CoreServices/.diagnostics/Drivers/HardwareDrivers/Product.efi").is_file()
                    )
                else:
                    self.assertFalse((release_root / "boot.efi").exists())
                    self.assertFalse((release_root / "BridgeVersion.bin").exists())

                # Kernel Add kexts
                enabled_kexts = [k["BundlePath"] for k in cfg["Kernel"]["Add"] if k.get("Enabled")]
                self.assertIn("Lilu.kext", enabled_kexts)
                self.assertIn("T2TahoeFixup.kext", enabled_kexts)
                self.assertLess(enabled_kexts.index("Lilu.kext"), enabled_kexts.index("T2TahoeFixup.kext"))

                if model in DROPPED_WIFI_MODELS:
                    self.assertIn("T2WLANInjector.kext", enabled_kexts)
                    self.assertIn("T2WLANHashstore.kext", enabled_kexts)
                else:
                    self.assertNotIn("T2WLANInjector.kext", enabled_kexts)
                    self.assertNotIn("T2WLANHashstore.kext", enabled_kexts)

                for forbidden_kext in (
                    "AMFIPass.kext",
                    "AppleALC.kext",
                    "RestrictEvents.kext",
                    "WhateverGreen.kext",
                    "CSLVFixup.kext",
                    "AutoPkgInstaller.kext",
                    "RSRHelper.kext",
                    "IOS3XeFamily.kext",
                    "EFICheckDisabler.kext",
                    "ASPP-Override.kext",
                    "BlueToolFixup.kext",
                    "NVMeFix.kext",
                ):
                    self.assertNotIn(forbidden_kext, enabled_kexts, msg=f"{forbidden_kext} leaked onto {model}")

                # NVRAM & boot-args invariants
                apple_nvram = cfg["NVRAM"]["Add"][APPLE_NVRAM_GUID]
                boot_args_str = apple_nvram.get("boot-args", "")
                self.assertLessEqual(len(boot_args_str), 255)
                boot_args = boot_args_str.split()
                self.assertIn("-no_compat_check", boot_args)
                self.assertIn("keepsyms=1", boot_args)
                for forbidden_arg in (
                    *misc._T2_DEAD_BOOT_ARGS,
                    "amfi=0x80",
                    "-igfxvesa",
                    "-wegoff",
                    "-t2tahoeforce",
                    "igfxonln=1",
                    "debug=0x100",
                ):
                    self.assertNotIn(forbidden_arg, boot_args)
                self.assertFalse(any(a.startswith("agdpmod=") for a in boot_args))
                self.assertFalse(any(misc._is_t2_panic_halting_debug_arg(a) for a in boot_args))

                self.assertEqual(apple_nvram.get("csr-active-config"), b"\x00\x00\x00\x00")
                self.assertNotIn("BridgeOSHardwareModel", apple_nvram)
                self.assertNotIn("IAS_ENV_SKIP_ATTESTATION", apple_nvram)
                nvram_delete = cfg["NVRAM"]["Delete"].get(APPLE_NVRAM_GUID, [])
                for required_delete_key in (
                    "BridgeOSHardwareModel",
                    "IAS_ENV_SKIP_ATTESTATION",
                    "boot-image",
                    "boot-image-key",
                    "boot-signature",
                    "IOHibernateRTCVariables",
                ):
                    self.assertIn(required_delete_key, nvram_delete)
            finally:
                tmp.cleanup()

    def test_install_to_mounted_efi_handles_bridge_version_paths(self) -> None:
        expected_bv = build.T2_BRIDGE_VERSION_BIN
        real_run = subprocess.run

        def run_without_disklabel(cmd, *args, **kwargs):
            if cmd and Path(cmd[0]).name == "disklabel":
                return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")
            return real_run(cmd, *args, **kwargs)

        def run_install(model: str, esp: Path, *, boot_efi: bool = False) -> None:
            with tempfile.TemporaryDirectory(prefix="oclp-t2-inst-build-") as build_tmp:
                c = constants.Constants()
                c.validate = True
                c.current_path = Path(build_tmp)
                c.custom_model = model
                c.computer = example_data.MacBookPro.MacBookPro151_Stock
                defaults.GenerateDefaults(model, False, c, ignore_settings_file=True)
                c.boot_efi = boot_efi
                utilities.disable_cls()
                build.BuildOpenCore(model, c)

                installer = install.disk_installation(c)
                mount_info = {
                    "partition": "disk99s1",
                    "mount_path": esp,
                    "sd_type": "Test USB",
                    "ssd_type": True,
                    "disk_type": "USB",
                }
                with mock.patch("opencore_legacy_patcher.support.install.subprocess.run", side_effect=run_without_disklabel), \
                     mock.patch.object(installer, "unmount_efi", return_value=None):
                    self.assertTrue(installer.install_to_mounted_efi(mount_info))

        # 1) Standard T2 install (boot_efi=False)
        with tempfile.TemporaryDirectory(prefix="oclp-t2-esp-std-") as esp_tmp:
            esp = Path(esp_tmp)
            run_install("MacBookPro15,1", esp, boot_efi=False)
            self.assertEqual((esp / "EFI/OC/BridgeVersion.bin").read_bytes(), expected_bv)
            self.assertEqual((esp / "System/Library/CoreServices/BridgeVersion.bin").read_bytes(), expected_bv)
            self.assertFalse((esp / "BridgeVersion.bin").exists())
            self.assertFalse((esp / "EFI/BOOT/BridgeVersion.bin").exists())

        # 2) Standard T2 install with boot_efi=True moves BridgeVersion.bin into EFI/BOOT
        with tempfile.TemporaryDirectory(prefix="oclp-t2-esp-bootefi-") as esp_tmp:
            esp = Path(esp_tmp)
            run_install("MacBookPro15,1", esp, boot_efi=True)
            self.assertEqual((esp / "EFI/OC/BridgeVersion.bin").read_bytes(), expected_bv)
            self.assertEqual((esp / "EFI/BOOT/BridgeVersion.bin").read_bytes(), expected_bv)
            self.assertTrue((esp / "EFI/BOOT/BOOTx64.efi").is_file())
            self.assertFalse((esp / "System").exists())

        # 3) Dual DisplayPort iMacPro1,1 stages root BridgeVersion.bin; reinstalling a
        #    non-Dual-DP model over the same ESP removes the stale root BridgeVersion.bin
        with tempfile.TemporaryDirectory(prefix="oclp-t2-esp-ddp-") as esp_tmp:
            esp = Path(esp_tmp)
            run_install("iMacPro1,1", esp, boot_efi=False)
            self.assertTrue((esp / "boot.efi").is_file())
            self.assertEqual((esp / "BridgeVersion.bin").read_bytes(), expected_bv)
            self.assertEqual((esp / "EFI/OC/BridgeVersion.bin").read_bytes(), expected_bv)
            self.assertEqual((esp / "System/Library/CoreServices/BridgeVersion.bin").read_bytes(), expected_bv)

            run_install("MacBookPro15,1", esp, boot_efi=False)
            self.assertFalse((esp / "boot.efi").exists())
            self.assertFalse((esp / "BridgeVersion.bin").exists())
            self.assertEqual((esp / "EFI/OC/BridgeVersion.bin").read_bytes(), expected_bv)
            self.assertEqual((esp / "System/Library/CoreServices/BridgeVersion.bin").read_bytes(), expected_bv)

    def test_kext_debug_and_windows_gmux_options(self) -> None:
        cfg, plist_path, tmp = _build_efi_for_test("Macmini8,1", custom_model="Macmini8,1", kext_debug=True, dgpu_switch=True)
        try:
            enabled_kexts = [k["BundlePath"] for k in cfg["Kernel"]["Add"] if k.get("Enabled")]
            self.assertIn("DebugEnhancer.kext", enabled_kexts)
            self.assertFalse(cfg["Booter"]["Quirks"]["SignalAppleOS"])
            if sys.platform == "darwin":
                proc = subprocess.run(
                    [str(constants.Constants().ocvalidate_path), str(plist_path)],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(proc.returncode, 0, msg=f"ocvalidate failed:\n{proc.stdout}{proc.stderr}")
        finally:
            tmp.cleanup()

        cfg_mbp, _, tmp2 = _build_efi_for_test("MacBookPro15,1", custom_model="MacBookPro15,1", dgpu_switch=True)
        try:
            self.assertTrue(cfg_mbp["Booter"]["Quirks"]["SignalAppleOS"])
        finally:
            tmp2.cleanup()

    def test_local_t2_wifi_kexts_require_matching_host_hardware(self) -> None:
        # Matching MacBookAir8,1 with BCM4355 (0x14E4:0x43DC) -> injects T2WLAN kexts
        cfg_ok, _, tmp1 = _build_efi_for_test(
            "MacBookAir8,1",
            custom_model=None,
            computer=example_data.MacBookAir.MacBookAir81_Stock,
        )
        try:
            enabled = [k["BundlePath"] for k in cfg_ok["Kernel"]["Add"] if k.get("Enabled")]
            self.assertIn("T2WLANInjector.kext", enabled)
            self.assertIn("T2WLANHashstore.kext", enabled)
        finally:
            tmp1.cleanup()

        # Mismatched Wi-Fi PCI ID on local build -> skips T2WLAN kexts
        wrong_wifi_host = device_probe.Computer(
            real_model="MacBookAir8,1",
            reported_model="MacBookAir8,1",
            wifi=device_probe.Broadcom(vendor_id=0x14E4, device_id=0x4464, class_code=0x028000),
            cpu=device_probe.CPU(name="Intel", flags=[], leafs=["AVX2"]),
            t2_chip=True,
        )
        cfg_bad, _, tmp2 = _build_efi_for_test(
            "MacBookAir8,1",
            custom_model=None,
            computer=wrong_wifi_host,
        )
        try:
            enabled = [k["BundlePath"] for k in cfg_bad["Kernel"]["Add"] if k.get("Enabled")]
            self.assertNotIn("T2WLANInjector.kext", enabled)
            self.assertNotIn("T2WLANHashstore.kext", enabled)
        finally:
            tmp2.cleanup()

        # Matching MacBookAir9,1 with BCM4377b (0x14E4:0x4488) -> injects T2WLAN kexts
        mba91_host = device_probe.Computer(
            real_model="MacBookAir9,1",
            reported_model="MacBookAir9,1",
            wifi=device_probe.Broadcom(vendor_id=0x14E4, device_id=0x4488, class_code=0x028000),
            cpu=device_probe.CPU(name="Intel", flags=[], leafs=["AVX2"]),
            t2_chip=True,
        )
        cfg_4377, _, tmp3 = _build_efi_for_test(
            "MacBookAir9,1",
            custom_model=None,
            computer=mba91_host,
        )
        try:
            enabled = [k["BundlePath"] for k in cfg_4377["Kernel"]["Add"] if k.get("Enabled")]
            self.assertIn("T2WLANInjector.kext", enabled)
            self.assertIn("T2WLANHashstore.kext", enabled)
        finally:
            tmp3.cleanup()

    def test_cleanup_removes_dsym_bundles_and_pci_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            c = constants.Constants()
            c.current_path = root
            c.recovery_status = True
            c.kexts_path.mkdir(parents=True)
            c.opencore_zip_copied.parent.mkdir(parents=True, exist_ok=True)
            c.opencore_zip_copied.write_bytes(b"zip")

            dsym_dir = c.kexts_path / "Lilu.kext.dSYM"
            (dsym_dir / "Contents").mkdir(parents=True)
            (dsym_dir / "Contents" / "Info.plist").write_text("dummy", encoding="utf-8")

            fake_cfg = {
                "ACPI": {"Add": [], "Delete": [], "Patch": []},
                "Booter": {"Patch": []},
                "Kernel": {"Add": [], "Block": [], "Force": [], "Patch": []},
                "Misc": {"Tools": []},
                "UEFI": {"Drivers": []},
            }
            build_support.BuildSupport("Macmini8,1", c, fake_cfg).cleanup()
            self.assertFalse(dsym_dir.exists())

        # Regression: PCI path traversal records PCI path, ancestor ACPI path, and missing hops
        class FakeEntry:
            def __init__(self, props: dict, *, loc: str = "", cls: bytes = b"IOPCIDevice", parent=None) -> None:
                self._props = props
                self._loc = loc
                self._cls = cls
                self._parent = parent

        def _fake_parent(entry, _plane, _unused=None):
            if entry._parent is None:
                return (1, None)
            return (0, entry._parent)

        def _fake_loc(entry, _plane, _unused=None):
            return (0, entry._loc.encode())

        def _fake_create_cf_prop(entry, key, _alloc, _opts):
            return entry._props.get(key)

        root_pci = FakeEntry({"_UID": 0, "acpi-path": "IOACPIPlane:/_SB/PCI0@0"}, cls=b"IOACPIPlatformDevice")
        bridge = FakeEntry({"acpi-path": "IOACPIPlane:/_SB/PCI0@0/RP01@1c0000"}, loc="1c,0", cls=b"IOPCIDevice", parent=root_pci)
        leaf = FakeEntry({}, loc="0,0", cls=b"IOPCIDevice", parent=bridge)

        dev = device_probe.Broadcom(vendor_id=0x14E4, device_id=0x43DC, class_code=0x028000)
        with (
            mock.patch.object(device_probe.ioreg, "IORegistryEntryGetParentEntry", side_effect=_fake_parent),
            mock.patch.object(device_probe.ioreg, "IORegistryEntryGetLocationInPlane", side_effect=_fake_loc),
            mock.patch.object(device_probe.ioreg, "io_name_t_to_str", side_effect=lambda b: b.decode()),
            mock.patch.object(device_probe.ioreg, "IORegistryEntryCreateCFProperty", side_effect=_fake_create_cf_prop),
            mock.patch.object(device_probe.ioreg, "corefoundation_to_native", side_effect=lambda x: x),
            mock.patch.object(device_probe.ioreg, "IOObjectRelease", return_value=0),
            mock.patch.object(device_probe.ioreg, "IOObjectConformsTo", side_effect=lambda e, cls: e._cls == cls),
        ):
            dev.populate_pci_path(leaf)

        self.assertEqual(dev.pci_path, "PciRoot(0x0)/Pci(0x1c,0x0)/Pci(0x0,0x0)")
        self.assertEqual(dev.acpi_parent_path, "IOACPIPlane:/_SB/PCI0@0/RP01@1c0000")
        self.assertEqual(dev.acpi_missing_hops, [(0, 0)])


class T2WifiFirmwareStagingTests(unittest.TestCase):
    def _create_mock_manifest_and_donor(self, root: Path) -> tuple[dict, Path]:
        donor_dir = root / "donor" / "C-4355__s-C1"
        donor_dir.mkdir(parents=True)
        files = {
            "hawaii.trx": b"trx-payload-bytes-0123456789",
            "hawaii.clmb": b"clmb-payload",
        }
        manifest = {}
        for name, data in files.items():
            (donor_dir / name).write_bytes(data)
            manifest[name] = (hashlib.sha256(data).hexdigest(), len(data))
        return {"C-4355__s-C1": manifest}, donor_dir

    def test_verify_and_stage_firmware_with_strict_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_str:
            root = Path(tmp_str)
            fake_manifests, donor_dir = self._create_mock_manifest_and_donor(root)
            target_root = root / "target"
            target_root.mkdir()

            mba_host = example_data.MacBookAir.MacBookAir81_Stock
            with (
                mock.patch.dict(t2_wifi_data.T2_WIFI_VERIFIED_MANIFESTS, fake_manifests, clear=True),
                mock.patch.dict(t2_wifi_data.T2_WIFI_VERIFIED_MANIFEST_REVISIONS, {}, clear=True),
            ):
                res = t2_wifi_firmware.verify_firmware_dir("C-4355__s-C1", donor_dir)
                self.assertTrue(res.ok)
                self.assertEqual(res.matched_files, 2)

                # Reject wrong host model
                ok_wrong, msg_wrong = t2_wifi_firmware.stage_firmware(
                    "MacBookAir8,1",
                    example_data.Macmini.Macmini81_Stock,
                    explicit_source=donor_dir,
                    target_root=target_root,
                    use_root=False,
                )
                self.assertFalse(ok_wrong)
                self.assertIn("Macmini8,1", msg_wrong)

                # Stage cleanly onto writable target_root without root
                ok, msg = t2_wifi_firmware.stage_firmware(
                    "MacBookAir8,1",
                    mba_host,
                    explicit_source=donor_dir,
                    target_root=target_root,
                    use_root=False,
                )
                self.assertTrue(ok, msg=msg)
                dest = target_root / "usr/local/share/firmware/wifi/C-4355__s-C1"
                self.assertTrue((dest / "hawaii.trx").is_file())
                self.assertTrue(t2_wifi_firmware.verify_firmware_dir("C-4355__s-C1", dest).ok)
                self.assertTrue(t2_wifi_firmware.is_firmware_staged("MacBookAir8,1", target_root=target_root))

                # Sealed System volume mount redirects to sibling "<Name> - Data" even when writable
                sys_vol = root / "Tahoe"
                data_vol = root / "Tahoe - Data"
                (sys_vol / "System/Library/CoreServices").mkdir(parents=True)
                (sys_vol / "System/Library/CoreServices/SystemVersion.plist").write_bytes(b"plist")
                data_vol.mkdir(parents=True)
                self.assertEqual(t2_wifi_firmware.resolve_target_root(sys_vol), data_vol.resolve())

                # Tampered file fails verification
                (donor_dir / "hawaii.clmb").write_bytes(b"tampered-xxx")
                bad = t2_wifi_firmware.verify_firmware_dir("C-4355__s-C1", donor_dir)
                self.assertFalse(bad.ok)
                self.assertTrue(any("SHA-256 mismatch" in e for e in bad.errors))

                # Escaping symlink fails verification
                outside = root / "outside.bin"
                outside.write_bytes(b"clmb-payload")
                (donor_dir / "hawaii.clmb").unlink()
                (donor_dir / "hawaii.clmb").symlink_to(outside)
                esc = t2_wifi_firmware.verify_firmware_dir("C-4355__s-C1", donor_dir)
                self.assertFalse(esc.ok)
                self.assertTrue(any("Symlink escapes" in e for e in esc.errors))

    def test_multi_revision_bcm4355_and_verified_bcm4377b_manifests(self) -> None:
        revs_4355 = t2_wifi_firmware.get_verified_manifests("C-4355__s-C1")
        self.assertGreaterEqual(len(revs_4355), 2)
        revs_4377 = t2_wifi_firmware.get_verified_manifests("C-4377__s-B3")
        self.assertGreaterEqual(len(revs_4377), 1)

        for model in ("MacBookAir9,1", "MacBookPro15,4", "MacBookPro16,3"):
            spec = t2_wifi_firmware.get_model_wifi_spec(model)
            self.assertEqual(spec, ("BCM4377b", "C-4377__s-B3", True))

        # Wrong host model is rejected cleanly for BCM4377b
        ok_wrong, msg_wrong = t2_wifi_firmware.stage_firmware(
            "MacBookPro15,4",
            example_data.Macmini.Macmini81_Stock,
            use_root=False,
        )
        self.assertFalse(ok_wrong)
        self.assertIn("BCM4377b", msg_wrong)
        self.assertIn("Macmini8,1", msg_wrong)

        # Multi-revision atomic check: matching rev1 or rev2 succeeds, mixed rev1+rev2 fails
        with tempfile.TemporaryDirectory() as tmp_str:
            root = Path(tmp_str)
            rev1_files = {"a.trx": b"rev1-trx", "b.clmb": b"rev1-clmb"}
            rev2_files = {"a.trx": b"rev2-trx-longer", "b.clmb": b"rev2-clmb"}
            fake_revs = {
                "C-4377__s-B3": {
                    "rev1": {k: (hashlib.sha256(v).hexdigest(), len(v)) for k, v in rev1_files.items()},
                    "rev2": {k: (hashlib.sha256(v).hexdigest(), len(v)) for k, v in rev2_files.items()},
                }
            }
            donor_rev2 = root / "donor_rev2" / "C-4377__s-B3"
            donor_rev2.mkdir(parents=True)
            for name, data in rev2_files.items():
                (donor_rev2 / name).write_bytes(data)

            donor_mixed = root / "donor_mixed" / "C-4377__s-B3"
            donor_mixed.mkdir(parents=True)
            (donor_mixed / "a.trx").write_bytes(rev1_files["a.trx"])
            (donor_mixed / "b.clmb").write_bytes(rev2_files["b.clmb"])

            target_root = root / "target"
            target_root.mkdir()
            mbp154_host = device_probe.Computer(
                real_model="MacBookPro15,4",
                reported_model="MacBookPro15,4",
                wifi=device_probe.Broadcom(vendor_id=0x14E4, device_id=0x4488, class_code=0x028000),
                cpu=device_probe.CPU(name="Intel", flags=[], leafs=["AVX2"]),
                t2_chip=True,
            )

            with (
                mock.patch.dict(t2_wifi_data.T2_WIFI_VERIFIED_MANIFESTS, {}, clear=True),
                mock.patch.dict(t2_wifi_data.T2_WIFI_VERIFIED_MANIFEST_REVISIONS, fake_revs, clear=True),
            ):
                mixed_res = t2_wifi_firmware.verify_firmware_dir("C-4377__s-B3", donor_mixed)
                self.assertFalse(mixed_res.ok)

                ok, msg = t2_wifi_firmware.stage_firmware(
                    "MacBookPro15,4",
                    mbp154_host,
                    explicit_source=donor_rev2,
                    target_root=target_root,
                    use_root=False,
                )
                self.assertTrue(ok, msg=msg)
                self.assertIn("rev2", msg)
                self.assertTrue(t2_wifi_firmware.is_firmware_staged("MacBookPro15,4", target_root=target_root))


class T2PreflightAndGUITests(unittest.TestCase):
    def test_preflight_not_applicable_for_non_t2_native_t2_and_external_builds(self) -> None:
        state_non_t2 = t2_preflight.T2HostState(host_model="iMac19,1")
        self.assertEqual(t2_preflight.evaluate_t2_preflight(state_non_t2, "iMac19,1").status, "not_applicable")
        self.assertEqual(t2_preflight.evaluate_t2_preflight(state_non_t2, "Macmini8,1").status, "not_applicable")

        state_native_t2 = t2_preflight.T2HostState(host_model="iMac20,1")
        self.assertEqual(t2_preflight.evaluate_t2_preflight(state_native_t2, "iMac20,1").status, "not_applicable")
        self.assertEqual(t2_preflight.evaluate_t2_preflight(state_native_t2, "Macmini8,1").status, "not_applicable")

    def test_preflight_blocks_on_critical_t2_misconfigurations(self) -> None:
        state = t2_preflight.T2HostState(
            host_model="Macmini8,1",
            coprocessor_version=0x10000,
            secure_boot_policy=2,
            bridge_build="21P5000",
            bos_update_started=True,
            failed_boot_policy=2,
            apple_vtd_attached=False,
        )
        res = t2_preflight.evaluate_t2_preflight(state, "Macmini8,1")
        self.assertTrue(res.blocked)
        self.assertEqual(res.status, "block")
        self.assertEqual(res.bridge_train, 21)
        self.assertGreaterEqual(len(res.blocks), 6)

    def test_preflight_clean_pass_sip_ssv_and_wifi_warnings(self) -> None:
        good_mba = t2_preflight.T2HostState(
            host_model="MacBookAir8,2",
            coprocessor_version=0x20000,
            secure_boot_policy=0,
            bridge_build="24P6005",
            apple_vtd_attached=True,
            filevault_enabled=True,
            t2_wifi_firmware_staged=True,
            sip_status=0,
            ssv_sealed=True,
        )
        res_pass = t2_preflight.evaluate_t2_preflight(good_mba, "MacBookAir8,2")
        self.assertEqual(res_pass.status, "pass")
        self.assertFalse(res_pass.blocked)
        self.assertEqual(res_pass.warnings, [])
        report_pass = t2_preflight.format_preflight_report(good_mba, res_pass)
        self.assertIn("System Integrity Protection (SIP): Enabled (0x0)", report_pass)
        self.assertIn("APFS Signed System Volume (SSV): Sealed", report_pass)

        # Modified SIP + unsealed SSV + unstaged BCM4377b produce explicit warnings
        warn_mba91 = t2_preflight.T2HostState(
            host_model="MacBookAir9,1",
            coprocessor_version=0x20000,
            secure_boot_policy=0,
            bridge_build="24P6005",
            apple_vtd_attached=True,
            filevault_enabled=True,
            t2_wifi_firmware_staged=False,
            sip_status=0x803,
            ssv_sealed=False,
        )
        res_warn = t2_preflight.evaluate_t2_preflight(warn_mba91, "MacBookAir9,1")
        self.assertEqual(res_warn.status, "warn")
        self.assertFalse(res_warn.blocked)
        self.assertTrue(any("--stage_t2_wifi" in w and "C-4377__s-B3" in w for w in res_warn.warnings))
        self.assertTrue(any("0x803" in w for w in res_warn.warnings))
        self.assertTrue(any("unsealed" in w for w in res_warn.warnings))

        report_warn = t2_preflight.format_preflight_report(warn_mba91, res_warn)
        self.assertIn("System Integrity Protection (SIP): Modified (0x803)", report_warn)
        self.assertIn("APFS Signed System Volume (SSV): Unsealed", report_warn)
        self.assertIn("BCM4377b Wi-Fi Firmware: Not staged", report_warn)

    def test_preflight_probes_ignition_keys_dual_guid_bos_and_x86legacy_mismatch(self) -> None:
        nvram_map = {
            ("BOSUpdateStarted", t2_preflight.APPLE_IGNITION_GUID): b"\x01",
            ("ignition-failure-stage", t2_preflight.APPLE_IGNITION_GUID): b"stage1",
            ("AppleSecureBootPolicy", t2_preflight.APPLE_SECURE_BOOT_GUID): b"\x02",
            ("HardwareModel", t2_preflight.APPLE_SECURE_BOOT_GUID): "x86legacyap\x00",
        }

        def _fake_nvram(var, guid=None, *, decode=False):
            return nvram_map.get((var, guid))

        with (
            mock.patch.object(t2_preflight.utilities, "get_nvram", side_effect=_fake_nvram),
            mock.patch.object(t2_preflight.utilities, "get_sip_status", return_value=0),
            mock.patch.object(t2_preflight, "_read_coprocessor_version", return_value=0x20000),
            mock.patch.object(t2_preflight, "_probe_sp_ibridge", return_value=("24P6005", "iBridge: 24.16")),
            mock.patch.object(t2_preflight, "_probe_filevault", return_value=True),
            mock.patch.object(t2_preflight, "_probe_apple_vtd", return_value=True),
            mock.patch.object(t2_preflight, "_probe_t2_wifi_staged", return_value=None),
            mock.patch.object(t2_preflight, "_probe_ssv_sealed", return_value=True),
        ):
            state = t2_preflight.probe_t2_host_state("Macmini8,1")

        self.assertTrue(state.bos_update_started)
        self.assertTrue(state.ignition_failure_present)
        self.assertEqual(state.hardware_model, "x86legacyap")
        self.assertEqual(state.sip_status, 0)
        self.assertTrue(state.ssv_sealed)

        res = t2_preflight.evaluate_t2_preflight(state, "Macmini8,1")
        self.assertTrue(res.blocked)
        self.assertTrue(any("x86legacyap" in b for b in res.blocks))
        self.assertTrue(any("BOSUpdateStarted" in b for b in res.blocks))

    def test_t2_tools_panel_staging_and_non_dropped_host_branch(self) -> None:
        panel = gui_t2_tools.T2ToolsPanel.__new__(gui_t2_tools.T2ToolsPanel)
        panel.constants = constants.Constants()
        panel.constants.computer = types.SimpleNamespace(real_model="iMac20,1")
        panel.app = mock.Mock()
        panel._show_non_dropped_host_view = mock.Mock()

        with mock.patch.object(gui_t2_tools.t2_preflight, "probe_t2_host_state") as probe_mock:
            panel.refresh_status()
        panel._show_non_dropped_host_view.assert_called_once_with("iMac20,1")
        probe_mock.assert_not_called()

        # Local staging calls stage_t2_wifi_with_dialog(target_root=Path("/")) and refreshes on True
        panel.refresh_status = mock.Mock()
        with mock.patch.object(gui_t2_tools.gui_support, "stage_t2_wifi_with_dialog", return_value=True) as stage_mock:
            panel._on_stage_local()
        stage_mock.assert_called_once_with(panel.app, panel.constants, target_root=Path("/"))
        panel.refresh_status.assert_called_once()

        # External staging uses selected directory from DirDialog
        panel.refresh_status.reset_mock()

        class _FakeDirDlg:
            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def ShowModal(self):
                return gui_t2_tools.wx.ID_OK

            def GetPath(self):
                return "/Volumes/Tahoe - Data"

        with (
            mock.patch.object(gui_t2_tools.wx, "DirDialog", _FakeDirDlg),
            mock.patch.object(gui_t2_tools.gui_support, "stage_t2_wifi_with_dialog", return_value=True) as stage_ext,
        ):
            panel._on_stage_external()
        stage_ext.assert_called_once_with(panel.app, panel.constants, target_root=Path("/Volumes/Tahoe - Data"))
        panel.refresh_status.assert_called_once()

    def test_gui_build_panel_blocks_unsupported_offers_wifi_stage_and_warns(self) -> None:
        class _FakeDlg:
            next_results: list[int] = []
            created: list[_FakeDlg] = []

            def __init__(self, parent, message, caption, style):
                self.message = message
                self.caption = caption
                self.style = style
                self.destroyed = False
                self.labels = None
                _FakeDlg.created.append(self)

            def SetYesNoCancelLabels(self, yes, no, cancel):
                self.labels = (yes, no, cancel)

            def SetYesNoLabels(self, yes, no):
                self.labels = (yes, no)

            def ShowModal(self):
                return _FakeDlg.next_results.pop(0) if _FakeDlg.next_results else gui_build.wx.ID_OK

            def Destroy(self):
                self.destroyed = True

        def _make_panel(const: constants.Constants) -> gui_build.BuildPanel:
            p = gui_build.BuildPanel.__new__(gui_build.BuildPanel)
            p.constants = const
            p.app = mock.Mock()
            p.log_panel = mock.Mock()
            p.build_successful = False
            p._build = mock.Mock(side_effect=lambda: setattr(p, "build_successful", True))
            return p

        # 1) Native Tahoe T2 target is blocked before pre-flight or build
        c_native = constants.Constants()
        c_native.validate = False
        c_native.custom_model = None
        c_native.computer = types.SimpleNamespace(real_model="iMac20,1")
        p_native = _make_panel(c_native)
        _FakeDlg.created.clear()
        _FakeDlg.next_results = [gui_build.wx.ID_OK]
        with (
            mock.patch.object(gui_build.gui_support, "PayloadMount", return_value=mock.Mock(is_unpack_finished=lambda: True)),
            mock.patch.object(gui_build.wx, "MessageDialog", _FakeDlg),
        ):
            p_native.start()
        p_native._build.assert_not_called()
        self.assertEqual(_FakeDlg.created[0].caption, "Unsupported Mac Model")

        # 2) Hard pre-flight blocker stops before spawning build thread
        c_block = constants.Constants()
        c_block.validate = False
        c_block.custom_model = None
        c_block.computer = example_data.Macmini.Macmini81_Stock
        p_block = _make_panel(c_block)
        _FakeDlg.created.clear()
        _FakeDlg.next_results = [gui_build.wx.ID_OK]
        blocked = t2_preflight.T2PreflightResult(status="block", blocks=["Startup Security is Full Security"])
        with (
            mock.patch.object(gui_build.gui_support, "PayloadMount", return_value=mock.Mock(is_unpack_finished=lambda: True)),
            mock.patch.object(gui_build.t2_preflight, "run_t2_preflight", return_value=blocked),
            mock.patch.object(gui_build.wx, "MessageDialog", _FakeDlg),
        ):
            p_block.start()
        p_block._build.assert_not_called()
        p_block.log_panel.finish.assert_called_once_with(enable_primary=False)
        self.assertEqual(_FakeDlg.created[0].caption, "T2 Pre-Flight Check Failed")

        # 3) Unstaged dropped-Wi-Fi host offers "Stage Wi-Fi Now", suppresses duplicate Wi-Fi warning, and builds
        c_wifi = constants.Constants()
        c_wifi.validate = False
        c_wifi.custom_model = None
        c_wifi.computer = example_data.MacBookAir.MacBookAir81_Stock
        p_wifi = _make_panel(c_wifi)
        _FakeDlg.created.clear()
        _FakeDlg.next_results = [gui_build.wx.ID_YES, gui_build.wx.ID_NO]  # Stage Wi-Fi Now, then View Build Log
        wifi_warn = t2_preflight.T2PreflightResult(
            status="warn",
            warnings=["MacBookAir8,1 (BCM4355) uses SSV-safe firmware under /usr/local/share/firmware/wifi/C-4355__s-C1/"],
        )
        with (
            mock.patch.object(gui_build.gui_support, "PayloadMount", return_value=mock.Mock(is_unpack_finished=lambda: True)),
            mock.patch.object(gui_build.gui_support, "wait_for_thread", side_effect=lambda t: t.join()),
            mock.patch.object(gui_build.gui_support, "stage_t2_wifi_with_dialog", return_value=True) as stage_mock,
            mock.patch.object(gui_build.t2_preflight, "run_t2_preflight", return_value=wifi_warn),
            mock.patch.object(gui_build.t2_wifi_firmware, "is_firmware_staged", return_value=False),
            mock.patch.object(gui_build.wx, "MessageDialog", _FakeDlg),
        ):
            p_wifi.start()
        stage_mock.assert_called_once_with(p_wifi.app, c_wifi)
        p_wifi._build.assert_called_once()
        captions = [d.caption for d in _FakeDlg.created]
        self.assertEqual(captions, ["Stage SSV-Safe Wi-Fi Firmware?", "OpenCore Build Complete"])

        # 4) Non-Wi-Fi warning + user clicks No stops cleanly before building
        c_warn = constants.Constants()
        c_warn.validate = False
        c_warn.custom_model = None
        c_warn.computer = example_data.Macmini.Macmini81_Stock
        p_warn = _make_panel(c_warn)
        _FakeDlg.created.clear()
        _FakeDlg.next_results = [gui_build.wx.ID_NO]
        other_warn = t2_preflight.T2PreflightResult(status="warn", warnings=["T2 bridgeOS is older than 24P"])
        with (
            mock.patch.object(gui_build.gui_support, "PayloadMount", return_value=mock.Mock(is_unpack_finished=lambda: True)),
            mock.patch.object(gui_build.t2_preflight, "run_t2_preflight", return_value=other_warn),
            mock.patch.object(gui_build.wx, "MessageDialog", _FakeDlg),
        ):
            p_warn.start()
        p_warn._build.assert_not_called()
        self.assertEqual([d.caption for d in _FakeDlg.created], ["T2 Pre-Flight Warnings"])

    def test_settings_schema_is_t2_only_and_syncs_kext_debug(self) -> None:
        sp = gui_settings.SettingsPanel.__new__(gui_settings.SettingsPanel)
        sp.constants = constants.Constants()
        sp.constants.custom_model = "MacBookAir8,1"
        sp.constants.computer = example_data.MacBookAir.MacBookAir81_Stock
        schema = sp._settings_schema()

        self.assertEqual(list(schema.keys()), ["App & Updates", "Apple T2", "Boot & OpenCore", "Hardware"])
        self.assertTrue(schema["Apple T2"]["Run T2 Pre-Flight Check"]["condition"])
        self.assertTrue(schema["Apple T2"]["Stage T2 Wi-Fi Firmware"]["condition"])

        sp.constants.computer = device_probe.Computer(
            real_model="MacBookAir9,1",
            reported_model="MacBookAir9,1",
            wifi=device_probe.Broadcom(vendor_id=0x14E4, device_id=0x4488, class_code=0x028000),
            t2_chip=True,
        )
        self.assertTrue(sp._settings_schema()["Apple T2"]["Stage T2 Wi-Fi Firmware"]["condition"])

        sp.constants.computer = example_data.Macmini.Macmini81_Stock
        self.assertFalse(sp._settings_schema()["Apple T2"]["Stage T2 Wi-Fi Firmware"]["condition"])

        all_keys = {k for cat in schema.values() for k in cat.keys()}
        for removed_key in (
            "Allow native models",
            "SMBIOS Spoof Level",
            "Minimal",
            "T2 Installer Workaround",
            "FireWire Booting",
            "Disable CPUFriend",
            "Disable Firmware Throttling",
            "Mount Root Volume",
            "Save Root Volume",
            "Remove Unused KDKs",
            "XHCI Booting",
            "NVMe Booting",
            "Allow AppleALC Audio",
            "Wake on WLAN",
            "Disable Thunderbolt",
            "TeraScale 2 Acceleration",
            "FeatureUnlock",
            "Software DeMUX",
            "Disable mediaanalysisd service",
            "AMD GOP Injection",
            "Nvidia GOP Injection",
            "Graphics Override",
            "Disable Library Validation",
            "Disable AMFI",
            "Secure Boot Model",
            "3rd Party NVMe PM",
            "3rd Party SATA PM",
        ):
            self.assertNotIn(removed_key, all_keys, msg=f"Removed setting still present: {removed_key}")

        # Kext Debugging checkbox keeps kext_variant in sync
        sp.settings = schema
        sp.oc_settings_changed = False
        with mock.patch.object(sp, "_update_setting", side_effect=lambda var, val: setattr(sp.constants, var, val)):
            evt_on = mock.Mock(GetEventObject=lambda: mock.Mock(GetValue=lambda: True))
            sp._on_checkbox(evt_on, "Boot & OpenCore", "Kext Debugging")
            self.assertTrue(sp.constants.kext_debug)
            self.assertEqual(sp.constants.kext_variant, "DEBUG")

            evt_off = mock.Mock(GetEventObject=lambda: mock.Mock(GetValue=lambda: False))
            sp._on_checkbox(evt_off, "Boot & OpenCore", "Kext Debugging")
            self.assertFalse(sp.constants.kext_debug)
            self.assertEqual(sp.constants.kext_variant, "RELEASE")


class PackagingAndComplianceTests(unittest.TestCase):
    def test_release_workflow_targets_main_and_omits_ocpbp_and_volunteer_kit(self) -> None:
        wf = (REPO_ROOT / ".github/workflows/build-app-wxpython.yml").read_text(encoding="utf-8")
        self.assertIn("- main", wf)
        self.assertNotIn("rd/2018-mac-support", wf)
        self.assertNotIn("t2-volunteer-kit", wf)
        self.assertNotIn("AutoPkg-Assets", wf)
        self.assertNotIn("OCPBP", wf)
        self.assertNotIn("Universal-Binaries", wf)
        self.assertIn("Skipping GitHub Release upload: Developer ID signing/notarization secrets are not configured", wf)

    def test_licenses_notices_and_packaging_match_t2_only_components(self) -> None:
        root_lic = (REPO_ROOT / "LICENSE.txt").read_text(encoding="utf-8")
        self.assertIn("Dhinak G, Mykola Grymalyuk", root_lic)
        self.assertIn("Daniel Cook (cook0001)", root_lic)
        self.assertIn("This product includes software developed by Dortania and OpenCore Legacy Patcher contributors.", root_lic)

        notices = (REPO_ROOT / "THIRD-PARTY-NOTICES.txt").read_text(encoding="utf-8")
        for token in (
            "OpenCorePkg 1.0.9",
            "T2TahoeFixup 1.2.0",
            "Matteo Iaccarino",
            "Yan Zhaltkevich",
            "T2WLANInjector 1.2.0",
            "T2WLANHashstore 1.2.0",
            "Lilu 1.7.2",
            "DebugEnhancer 1.1.1",
            "OpenSSL 3.1.3",
            "GNU Binutils 2.41",
            "wxPython 4.2.2",
            "GNU GENERAL PUBLIC LICENSE",
            "Version 3, 29 June 2007",
            "Apache License",
            "WXWINDOWS LIBRARY LICENCE",
        ):
            self.assertIn(token, notices, msg=f"Missing {token!r} in THIRD-PARTY-NOTICES.txt")

        for removed_component in ("BlueToolFixup", "NVMeFix", "SimpleMSR"):
            self.assertNotIn(removed_component, notices)

        docs_lic = (REPO_ROOT / "docs/LICENSE.md").read_text(encoding="utf-8")
        for token in ("THIRD-PARTY-NOTICES.txt", "T2TahoeFixup 1.2.0", "T2WLANInjector 1.2.0", "OpenCorePkg 1.0.9", "OpenSSL 3.1.3"):
            self.assertIn(token, docs_lic)
        for removed_component in ("BlueToolFixup", "NVMeFix", "SimpleMSR"):
            self.assertNotIn(removed_component, docs_lic)

        spec = (REPO_ROOT / "OpenCore-Patcher-GUI.spec").read_text(encoding="utf-8")
        self.assertIn("('LICENSE.txt', '.')", spec)
        self.assertIn("('THIRD-PARTY-NOTICES.txt', '.')", spec)
        self.assertNotIn("Universal-Binaries.dmg", spec)

        app_mod = (REPO_ROOT / "ci_tooling/build_modules/application.py").read_text(encoding="utf-8")
        self.assertIn("THIRD-PARTY-NOTICES.txt", app_mod)
        self.assertNotIn("OpenCore-Post-Boot-Patcher", app_mod)

        pkg_mod = (REPO_ROOT / "ci_tooling/build_modules/package.py").read_text(encoding="utf-8")
        self.assertIn("pkg_license=", pkg_mod)
        self.assertNotIn("AutoPkg-Assets", pkg_mod)
        self.assertNotIn("OCPBP", pkg_mod)


if __name__ == "__main__":
    unittest.main()
