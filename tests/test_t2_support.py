"""Unit tests for Apple T2 macOS Tahoe EFI builder, SSV-safe Wi-Fi, and pre-flight gates."""

from __future__ import annotations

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
    from tests._linux_stubs import install_linux_stubs_if_needed
except ModuleNotFoundError:
    from _linux_stubs import install_linux_stubs_if_needed

install_linux_stubs_if_needed(include_packaging_stubs=True)

from opencore_legacy_patcher import constants
from opencore_legacy_patcher.datasets import example_data, model_array, t2_wifi_data
from opencore_legacy_patcher.detections import device_probe
from opencore_legacy_patcher.efi_builder import build
from opencore_legacy_patcher.support import defaults, t2_preflight, t2_wifi_firmware, utilities

REPO_ROOT = Path(__file__).resolve().parent.parent
APPLE_NVRAM_GUID = "7C436110-AB2A-4BBB-A880-FE41995C9F82"


def _build_efi_for_test(
    model: str,
    *,
    custom_model: str | None = None,
    computer=None,
    serial_settings: str = "None",
    allow_oc_everywhere: bool = False,
    allow_native_spoofs: bool = False,
    custom_sn: str = "",
    custom_mlb: str = "",
) -> tuple[dict, Path, tempfile.TemporaryDirectory]:
    tmp = tempfile.TemporaryDirectory(prefix="oclp-t2-test-")
    c = constants.Constants()
    c.validate = True
    c.current_path = Path(tmp.name)
    c.custom_model = custom_model
    c.computer = computer or example_data.Macmini.Macmini81_Stock
    c.serial_settings = serial_settings
    c.allow_oc_everywhere = allow_oc_everywhere
    c.allow_native_spoofs = allow_native_spoofs
    c.custom_serial_number = custom_sn
    c.custom_board_serial_number = custom_mlb

    if serial_settings == "None" and not allow_oc_everywhere:
        defaults.GenerateDefaults(model, custom_model is None, c, ignore_settings_file=True)
        c.serial_settings = serial_settings
        c.custom_serial_number = custom_sn
        c.custom_board_serial_number = custom_mlb

    utilities.disable_cls()
    build.BuildOpenCore(model, c)
    plist_path = c.plist_path
    cfg = plistlib.loads(plist_path.read_bytes())
    return cfg, plist_path, tmp


class T2ModelAndDefaultsTests(unittest.TestCase):
    def test_t2_model_lists_and_supported_smbios(self) -> None:
        self.assertEqual(len(model_array.T2Macs), 16)
        self.assertEqual(len(model_array.T2TahoeDroppedMacs), 10)
        self.assertEqual(set(model_array.SupportedSMBIOS), set(model_array.T2TahoeDroppedMacs))
        for model in model_array.T2TahoeDroppedMacs:
            self.assertIn(model, model_array.T2Macs)
            self.assertIn(model, model_array.SupportedSMBIOS)
            self.assertTrue(utilities.is_t2_mac(model))
            self.assertTrue(utilities.is_unsupported_t2_mac(model))

        for native_t2 in ("MacBookPro16,1", "MacBookPro16,2", "MacBookPro16,4", "iMac20,1", "iMac20,2", "MacPro7,1"):
            self.assertTrue(utilities.is_t2_mac(native_t2))
            self.assertFalse(utilities.is_unsupported_t2_mac(native_t2))
            self.assertNotIn(native_t2, model_array.SupportedSMBIOS)

        for non_t2 in ("iMac19,1", "MacPro6,1", "MacBookPro14,3", "Mac15,3"):
            self.assertFalse(utilities.is_t2_mac(non_t2))
            self.assertFalse(utilities.is_unsupported_t2_mac(non_t2))
            self.assertNotIn(non_t2, model_array.SupportedSMBIOS)

    def test_defaults_preserve_sip_and_disable_secure_boot_model_on_t2(self) -> None:
        for model in model_array.T2Macs:
            c = constants.Constants()
            c.custom_model = model
            defaults.GenerateDefaults(model, False, c, ignore_settings_file=True)
            self.assertTrue(c.sip_status, msg=f"T2 model {model} should preserve SIP/SSV by default")
            self.assertFalse(c.secure_status, msg=f"T2 model {model} must disable OpenCore SecureBootModel")
            self.assertFalse(c.force_vmm, msg=f"T2 model {model} must not force RestrictEvents VMM")
            self.assertEqual(c.serial_settings, "None", msg=f"T2 model {model} must keep native SMBIOS by default")

    def test_t2_only_gating_blocks_non_t2_across_builder_cli_esp_and_gui(self) -> None:
        import argparse
        from opencore_legacy_patcher.ocpbp import esp_sync
        from opencore_legacy_patcher.support import arguments
        from opencore_legacy_patcher.wx_gui import gui_support

        # 1) BuildOpenCore rejects non-T2 models
        for bad_model in ("iMac19,1", "MacPro6,1", "MacBookPro14,1", "Mac15,3"):
            with tempfile.TemporaryDirectory() as tmp:
                c = constants.Constants()
                c.current_path = Path(tmp)
                c.custom_model = bad_model
                with self.assertRaises(ValueError) as ctx:
                    build.BuildOpenCore(bad_model, c)
                self.assertIn("Apple T2", str(ctx.exception))

        # 2) ESPSyncManager rejects non-T2 models even with allow_oc_everywhere=True
        gconst = constants.Constants()
        gconst.allow_oc_everywhere = True
        gconst.computer = types.SimpleNamespace(real_model="MacPro6,1")
        with mock.patch.object(esp_sync.ESPSyncManager, "discover_esp_targets", return_value=[]):
            with self.assertRaises(ValueError) as ctx:
                esp_sync.ESPSyncManager(gconst).sync_internal_esp(esp_partition="disk0s1", model="MacPro6,1", mode="rebuild")
            self.assertIn("Apple T2", str(ctx.exception))

        # 3) CLI --build rejects non-T2 model even when --support_all is passed
        cli_c = constants.Constants()
        cli_c.computer = types.SimpleNamespace(real_model="Mac15,3")
        build_args = argparse.Namespace(
            validate=False,
            ocpbp=False,
            target_vol=None,
            unpatch_target_vol=None,
            sync_esp=False,
            offline_assets_dir=None,
            stage_t2_wifi=False,
            build=True,
            model="iMac19,1",
            support_all=True,
            patch_sys_vol=False,
            unpatch_sys_vol=False,
            prepare_for_update=False,
            cache_os=False,
            auto_patch=False,
        )
        with self.assertRaises(SystemExit) as exit_ctx:
            arguments.arguments(cli_c, parsed_args=build_args)
        self.assertEqual(exit_ctx.exception.code, 1)

        # 4) GUI CheckProperties.host_can_build enforces T2-only while allowing external T2 builds from Apple Silicon
        gui_c = constants.Constants()
        gui_c.computer = types.SimpleNamespace(real_model="Mac15,3", t2_chip=False)
        gui_c.custom_model = None
        gui_c.allow_oc_everywhere = True
        self.assertFalse(gui_support.CheckProperties(gui_c).host_can_build())

        gui_c.custom_model = "MacBookAir8,1"
        self.assertTrue(gui_support.CheckProperties(gui_c).host_can_build())

        gui_c.custom_model = "iMac19,1"
        self.assertFalse(gui_support.CheckProperties(gui_c).host_can_build())

        gui_c.custom_model = None
        gui_c.allow_oc_everywhere = False
        gui_c.computer = types.SimpleNamespace(real_model="iMac20,1", t2_chip=True)
        self.assertFalse(gui_support.CheckProperties(gui_c).host_can_build())
        gui_c.allow_oc_everywhere = True
        self.assertTrue(gui_support.CheckProperties(gui_c).host_can_build())

        gui_c.allow_oc_everywhere = False
        gui_c.computer = types.SimpleNamespace(real_model="Macmini8,1", t2_chip=True)
        self.assertTrue(gui_support.CheckProperties(gui_c).host_can_build())


class T2EFIBuilderTests(unittest.TestCase):
    def test_authentic_smbios_dropped_t2_invariants_and_ocvalidate(self) -> None:
        for model in ("Macmini8,1", "MacBookPro15,1", "iMacPro1,1", "MacBookAir8,1", "MacBookPro15,4"):
            cfg, plist_path, tmp = _build_efi_for_test(model, custom_model=model)
            try:
                if sys.platform == "darwin":
                    proc = subprocess.run(
                        [str(constants.Constants().ocvalidate_path), str(plist_path)],
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(proc.returncode, 0, msg=f"ocvalidate failed for {model}:\n{proc.stdout}{proc.stderr}")

                self.assertEqual(cfg["Misc"]["Security"]["SecureBootModel"], "Disabled")
                self.assertEqual(cfg["Misc"]["Security"]["DmgLoading"], "Any")
                self.assertEqual(cfg["Misc"]["Security"]["ApECID"], 0)
                self.assertTrue(cfg["Booter"]["Quirks"]["ProtectSecureBoot"])
                self.assertTrue(cfg["Booter"]["Quirks"]["ForceBooterSignature"])
                self.assertFalse(cfg["Kernel"]["Quirks"]["DisableIoMapper"])
                self.assertFalse(cfg["Kernel"]["Quirks"]["DisableIoMapperMapping"])
                self.assertFalse(cfg["Kernel"]["Quirks"]["CustomSMBIOSGuid"])
                self.assertFalse(cfg["PlatformInfo"]["Automatic"])
                self.assertFalse(cfg["PlatformInfo"]["UpdateSMBIOS"])
                self.assertFalse(cfg["PlatformInfo"]["UpdateDataHub"])
                self.assertFalse(cfg["PlatformInfo"]["UpdateNVRAM"])
                self.assertFalse(cfg["UEFI"]["ProtocolOverrides"]["DataHub"])
                self.assertEqual(cfg["UEFI"]["AppleInput"]["SimpleTextInputEx"], "Disabled")

                enabled_kexts = [k["BundlePath"] for k in cfg["Kernel"]["Add"] if k.get("Enabled")]
                self.assertIn("Lilu.kext", enabled_kexts)
                self.assertIn("T2TahoeFixup.kext", enabled_kexts)
                self.assertLess(enabled_kexts.index("Lilu.kext"), enabled_kexts.index("T2TahoeFixup.kext"))
                self.assertNotIn("RestrictEvents.kext", enabled_kexts)
                self.assertNotIn("WhateverGreen.kext", enabled_kexts)
                self.assertNotIn("AMFIPass.kext", enabled_kexts)
                self.assertIn("EFICheckDisabler.kext", enabled_kexts)

                boot_args = cfg["NVRAM"]["Add"][APPLE_NVRAM_GUID].get("boot-args", "").split()
                self.assertIn("-no_compat_check", boot_args)
                self.assertNotIn("igfxonln=1", boot_args)
                self.assertFalse(any(a.startswith("agdpmod=") for a in boot_args))
                self.assertEqual(
                    cfg["NVRAM"]["Add"][APPLE_NVRAM_GUID].get("csr-active-config"),
                    b"\x00\x00\x00\x00",
                )

                for guid_map in cfg["NVRAM"]["Add"].values():
                    if isinstance(guid_map, dict):
                        self.assertNotIn("BridgeOSHardwareModel", guid_map)
                self.assertIn("BridgeOSHardwareModel", cfg["NVRAM"]["Delete"][APPLE_NVRAM_GUID])

                arv_enabled = [
                    p for p in cfg["Booter"]["Patch"]
                    if p.get("Comment") == "Redirect T2 ARV root-hash manifest to x86legacyap" and p.get("Enabled")
                ]
                self.assertEqual(len(arv_enabled), 1)

                if model == "MacBookAir8,1":
                    self.assertIn("T2WLANInjector.kext", enabled_kexts)
                    self.assertIn("T2WLANHashstore.kext", enabled_kexts)
                else:
                    self.assertNotIn("T2WLANInjector.kext", enabled_kexts)
                    self.assertNotIn("T2WLANHashstore.kext", enabled_kexts)
            finally:
                tmp.cleanup()

    def test_native_tahoe_t2_skips_t2tahoefixup_and_arv_patch(self) -> None:
        cfg, _, tmp = _build_efi_for_test("iMac20,1", custom_model="iMac20,1")
        try:
            enabled_kexts = [k["BundlePath"] for k in cfg["Kernel"]["Add"] if k.get("Enabled")]
            self.assertNotIn("T2TahoeFixup.kext", enabled_kexts)
            self.assertNotIn("RestrictEvents.kext", enabled_kexts)
            self.assertNotIn("WhateverGreen.kext", enabled_kexts)
            self.assertEqual(cfg["Misc"]["Security"]["SecureBootModel"], "Disabled")
            self.assertFalse(cfg["UEFI"]["ProtocolOverrides"]["DataHub"])
            arv_enabled = [
                p for p in cfg["Booter"]["Patch"]
                if p.get("Comment") == "Redirect T2 ARV root-hash manifest to x86legacyap" and p.get("Enabled")
            ]
            self.assertEqual(len(arv_enabled), 0)
        finally:
            tmp.cleanup()

    def test_spoofed_t2_preserves_datahub_and_selects_target_gpu_agdpmod(self) -> None:
        # Non-Navi T2 (MacBookPro15,1) with explicit Moderate spoof -> vit9696 + DataHub=False
        cfg_mbp, _, tmp1 = _build_efi_for_test("MacBookPro15,1", custom_model="MacBookPro15,1", serial_settings="Moderate")
        try:
            self.assertFalse(cfg_mbp["UEFI"]["ProtocolOverrides"]["DataHub"])
            enabled = [k["BundlePath"] for k in cfg_mbp["Kernel"]["Add"] if k.get("Enabled")]
            self.assertIn("WhateverGreen.kext", enabled)
            boot_args = cfg_mbp["NVRAM"]["Add"][APPLE_NVRAM_GUID].get("boot-args", "").split()
            self.assertIn("agdpmod=vit9696", boot_args)
            self.assertNotIn("agdpmod=pikera", boot_args)
        finally:
            tmp1.cleanup()

        # Navi T2 (iMac20,1) with explicit Minimal spoof -> pikera + DataHub=False
        cfg_imac, _, tmp2 = _build_efi_for_test("iMac20,1", custom_model="iMac20,1", serial_settings="Minimal")
        try:
            self.assertFalse(cfg_imac["UEFI"]["ProtocolOverrides"]["DataHub"])
            enabled = [k["BundlePath"] for k in cfg_imac["Kernel"]["Add"] if k.get("Enabled")]
            self.assertIn("WhateverGreen.kext", enabled)
            boot_args = cfg_imac["NVRAM"]["Add"][APPLE_NVRAM_GUID].get("boot-args", "").split()
            self.assertIn("agdpmod=pikera", boot_args)
        finally:
            tmp2.cleanup()

        # Custom serial with serial_settings=None still preserves DataHub=False on T2
        cfg_sn, _, tmp3 = _build_efi_for_test(
            "Macmini8,1",
            custom_model="Macmini8,1",
            serial_settings="None",
            custom_sn="C07TEST00001",
            custom_mlb="C0780000000000001",
        )
        try:
            self.assertFalse(cfg_sn["UEFI"]["ProtocolOverrides"]["DataHub"])
        finally:
            tmp3.cleanup()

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
            with mock.patch.dict(t2_wifi_data.T2_WIFI_VERIFIED_MANIFESTS, fake_manifests, clear=True):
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

    def test_pending_bcm4377b_returns_clean_message(self) -> None:
        ok, msg = t2_wifi_firmware.stage_firmware(
            "MacBookPro15,4",
            example_data.Macmini.Macmini81_Stock,
            use_root=False,
        )
        self.assertFalse(ok)
        self.assertIn("BCM4377b", msg)


class T2PreflightTests(unittest.TestCase):
    def test_not_applicable_for_non_t2_and_external_builds(self) -> None:
        state = t2_preflight.T2HostState(host_model="iMac19,1")
        self.assertEqual(t2_preflight.evaluate_t2_preflight(state, "iMac19,1").status, "not_applicable")
        self.assertEqual(t2_preflight.evaluate_t2_preflight(state, "Macmini8,1").status, "not_applicable")

    def test_blocks_on_critical_t2_misconfigurations(self) -> None:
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

    def test_clean_pass_and_ssv_safe_wifi_warning(self) -> None:
        good_mba = t2_preflight.T2HostState(
            host_model="MacBookAir8,2",
            coprocessor_version=0x20000,
            secure_boot_policy=0,
            bridge_build="24P6005",
            apple_vtd_attached=True,
            filevault_enabled=True,
            t2_wifi_firmware_staged=True,
        )
        res_pass = t2_preflight.evaluate_t2_preflight(good_mba, "MacBookAir8,2")
        self.assertEqual(res_pass.status, "pass")
        self.assertFalse(res_pass.blocked)
        self.assertEqual(res_pass.warnings, [])

        unstaged_mba = t2_preflight.T2HostState(
            host_model="MacBookAir8,2",
            coprocessor_version=0x20000,
            secure_boot_policy=0,
            bridge_build="24P6005",
            apple_vtd_attached=True,
            filevault_enabled=True,
            t2_wifi_firmware_staged=False,
        )
        res_warn = t2_preflight.evaluate_t2_preflight(unstaged_mba, "MacBookAir8,2")
        self.assertEqual(res_warn.status, "warn")
        self.assertFalse(res_warn.blocked)
        self.assertTrue(any("--stage_t2_wifi" in w for w in res_warn.warnings))

    def test_release_workflow_packages_t2_volunteer_kit(self) -> None:
        wf = (REPO_ROOT / ".github/workflows/build-app-wxpython.yml").read_text(encoding="utf-8")
        self.assertIn("rd/2018-mac-support", wf)
        self.assertIn("t2-volunteer-kit/build_volunteer_kit.py", wf)
        self.assertIn("T2-Tahoe-Test-EFI.zip", wf)
        self.assertIn("*-Diag-EFI.zip", wf)

    def test_licenses_and_third_party_notices_complete_and_packaged(self) -> None:
        root_lic = (REPO_ROOT / "LICENSE.txt").read_text(encoding="utf-8")
        self.assertIn("Dhinak G, Mykola Grymalyuk", root_lic)
        self.assertIn("Daniel Cook (cook0001)", root_lic)
        self.assertIn("This product includes software developed by Dortania and OpenCore Legacy Patcher contributors.", root_lic)

        notices = (REPO_ROOT / "THIRD-PARTY-NOTICES.txt").read_text(encoding="utf-8")
        for token in (
            "OpenCorePkg 1.0.9",
            "T2TahoeFixup 1.1.8",
            "Matteo Iaccarino",
            "Yan Zhaltkevich",
            "T2WLANInjector 1.1.8",
            "T2WLANHashstore 1.1.8",
            "Lilu 1.7.2",
            "BlueToolFixup 2.7.2",
            "NVMeFix 1.1.3-PMFix",
            "SimpleMSR 1.0.0",
            "OpenSSL 3.1.3",
            "GNU Binutils 2.41",
            "wxPython 4.2.2",
            "GNU GENERAL PUBLIC LICENSE",
            "Version 3, 29 June 2007",
            "Apache License",
            "WXWINDOWS LIBRARY LICENCE",
        ):
            self.assertIn(token, notices, msg=f"Missing {token!r} in THIRD-PARTY-NOTICES.txt")

        efi_notices = (REPO_ROOT / "t2-volunteer-kit/THIRD-PARTY-NOTICES-EFI.txt").read_text(encoding="utf-8")
        for token in ("OpenCorePkg 1.0.9", "Lilu 1.7.2", "DebugEnhancer 1.1.1", "T2TahoeFixup 1.1.8", "T2WLANInjector 1.1.8"):
            self.assertIn(token, efi_notices, msg=f"Missing {token!r} in THIRD-PARTY-NOTICES-EFI.txt")

        docs_lic = (REPO_ROOT / "docs/LICENSE.md").read_text(encoding="utf-8")
        for token in ("THIRD-PARTY-NOTICES.txt", "T2TahoeFixup 1.1.8", "T2WLANInjector 1.1.8", "OpenCorePkg 1.0.9", "BlueToolFixup 2.7.2", "OpenSSL 3.1.3"):
            self.assertIn(token, docs_lic, msg=f"Missing {token!r} in docs/LICENSE.md")

        spec = (REPO_ROOT / "OpenCore-Patcher-GUI.spec").read_text(encoding="utf-8")
        self.assertIn("('LICENSE.txt', '.')", spec)
        self.assertIn("('THIRD-PARTY-NOTICES.txt', '.')", spec)

        app_mod = (REPO_ROOT / "ci_tooling/build_modules/application.py").read_text(encoding="utf-8")
        self.assertIn("THIRD-PARTY-NOTICES.txt", app_mod)

        pkg_mod = (REPO_ROOT / "ci_tooling/build_modules/package.py").read_text(encoding="utf-8")
        self.assertIn("pkg_license=", pkg_mod)

        kit_script = (REPO_ROOT / "t2-volunteer-kit/build_volunteer_kit.py").read_text(encoding="utf-8")
        self.assertIn("THIRD-PARTY-NOTICES-EFI.txt", kit_script)

    def test_gui_build_panel_respects_t2_preflight_block_and_warning(self) -> None:
        from opencore_legacy_patcher.wx_gui import gui_build

        class _FakeDlg:
            next_result = 0
            created = []

            def __init__(self, parent, message, caption, style):
                self.message = message
                self.caption = caption
                self.style = style
                self.destroyed = False
                _FakeDlg.created.append(self)

            def ShowModal(self):
                return _FakeDlg.next_result

            def Destroy(self):
                self.destroyed = True

        # 1) Hard blocker stops before spawning build thread
        c = constants.Constants()
        c.validate = False
        c.custom_model = None
        c.computer = types.SimpleNamespace(real_model="Macmini8,1")

        panel = gui_build.BuildPanel.__new__(gui_build.BuildPanel)
        panel.constants = c
        panel.app = mock.Mock()
        panel.log_panel = mock.Mock()
        panel.build_successful = False
        panel._build = mock.Mock()

        _FakeDlg.created.clear()
        blocked = t2_preflight.T2PreflightResult(status="block", blocks=["Startup Security is Full Security"])
        with (
            mock.patch.object(gui_build.gui_support, "PayloadMount", return_value=mock.Mock(is_unpack_finished=lambda: True)),
            mock.patch.object(gui_build.t2_preflight, "run_t2_preflight", return_value=blocked),
            mock.patch.object(gui_build.wx, "MessageDialog", _FakeDlg),
        ):
            panel.start()

        panel._build.assert_not_called()
        panel.log_panel.finish.assert_called_once_with(enable_primary=False)
        self.assertEqual(len(_FakeDlg.created), 1)
        self.assertEqual(_FakeDlg.created[0].caption, "T2 Pre-Flight Check Failed")
        self.assertTrue(_FakeDlg.created[0].destroyed)
        panel.app.set_busy.assert_any_call(False)

        # 2) Warning + user clicks No stops cleanly before building
        panel2 = gui_build.BuildPanel.__new__(gui_build.BuildPanel)
        panel2.constants = c
        panel2.app = mock.Mock()
        panel2.log_panel = mock.Mock()
        panel2.build_successful = False
        panel2._build = mock.Mock()

        _FakeDlg.created.clear()
        _FakeDlg.next_result = gui_build.wx.ID_NO
        warned = t2_preflight.T2PreflightResult(status="warn", warnings=["Stage BCM4355 firmware"])
        with (
            mock.patch.object(gui_build.gui_support, "PayloadMount", return_value=mock.Mock(is_unpack_finished=lambda: True)),
            mock.patch.object(gui_build.t2_preflight, "run_t2_preflight", return_value=warned),
            mock.patch.object(gui_build.wx, "MessageDialog", _FakeDlg),
        ):
            panel2.start()

        panel2._build.assert_not_called()
        panel2.log_panel.finish.assert_called_once_with(enable_primary=False)
        self.assertEqual(len(_FakeDlg.created), 1)
        self.assertEqual(_FakeDlg.created[0].caption, "T2 Pre-Flight Warnings")
        self.assertTrue(_FakeDlg.created[0].destroyed)


if __name__ == "__main__":
    unittest.main()
