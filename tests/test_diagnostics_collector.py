import importlib.util
import io
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
COLLECTOR_SCRIPT = REPO_ROOT / "tools/diagnostics/Collect-OCLP-Diagnostics.command"
TRIAGE_SCRIPT = REPO_ROOT / "tools/diagnostics/triage_bundle.py"


def _load_triage_module():
    spec = importlib.util.spec_from_file_location("triage_bundle", TRIAGE_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _build_synthetic_bundle(root: Path, include_leaks: bool = False) -> Path:
    bundle_dir = root / "oclp-diag-MacPro6,1-20261129-120000"
    (bundle_dir / "hardware").mkdir(parents=True)
    (bundle_dir / "system").mkdir(parents=True)
    (bundle_dir / "oclp/logs").mkdir(parents=True)
    (bundle_dir / "efi/esp_disk0s1").mkdir(parents=True)
    (bundle_dir / "logs/diagnostic_reports").mkdir(parents=True)
    (bundle_dir / "logs/unified_filtered").mkdir(parents=True)
    (bundle_dir / "logs/unified_full").mkdir(parents=True)
    (bundle_dir / "offline_target/oclp_logs").mkdir(parents=True)
    (bundle_dir / "offline_target/diagnostic_reports").mkdir(parents=True)
    (bundle_dir / "screenshots").mkdir(parents=True)

    manifest = {
        "schema_version": 1,
        "collector_version": "1.0.0",
        "captured_utc": "2026-11-29T18:00:00Z",
        "bundle_name": bundle_dir.name,
        "environment": {
            "is_recovery": False,
            "has_gui": True,
            "elevated": True,
            "elevation_method": "osascript",
        },
        "host": {
            "real_model": "MacPro6,1",
            "reported_model": "MacPro6,1",
            "build_model": "MacPro6,1",
            "macos_version": "26.1",
            "macos_build": "25B123",
            "xnu_release": "25.1.0",
            "oclp_nvram_version": "3.0.0",
            "opencore_nvram_version": "REL-104-2026-01-01",
            "root_patch_status": "3.0.0 (2026-11-28)",
        },
        "issue": {
            "stage": "Graphics / Metal / OpenCL / Video acceleration",
            "note": "WindowServer resets after sleep",
        },
        "counts": {
            "efi_trees": 1,
            "opencore_logs": 1,
            "patcher_logs": 1,
            "diagnostic_reports": 1,
            "var_logs": 1,
            "screenshots_captured": 1,
            "images_attached": 0,
        },
        "warnings": [],
    }
    (bundle_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (bundle_dir / "SUMMARY.md").write_text("# OCLP Diagnostic Bundle Summary\n", encoding="utf-8")

    (bundle_dir / "hardware/hardware_summary.txt").write_text(
        "CPU:                 Intel Xeon E5-1680 v2 (16 logical cores)\n"
        "Memory:              64 GB\n",
        encoding="utf-8",
    )
    sp_text = (
        "Graphics/Displays:\n\n"
        "    AMD FirePro D700:\n\n"
        "      Chipset Model: AMD FirePro D700\n"
        "      VRAM (Total): 6 GB\n"
        "      Vendor: AMD (0x1002)\n"
        "      Device ID: 0x6798\n"
        "      Metal Support: Metal 2\n"
    )
    if include_leaks:
        sp_text += "\n      Serial Number (system): C02TESTSERIAL9\n      Hardware UUID: 11111111-2222-3333-4444-555555555555\n"
    (bundle_dir / "hardware/system_profiler.txt").write_text(sp_text, encoding="utf-8")

    pci_tree = [
        {
            "IORegistryEntryName": "GFX0",
            "vendor-id": (0x1002).to_bytes(4, "little"),
            "device-id": (0x6798).to_bytes(4, "little"),
            "class-code": (0x030000).to_bytes(4, "little"),
            "IOName": "display",
        },
        {
            "IORegistryEntryName": "ARPT",
            "vendor-id": (0x14E4).to_bytes(4, "little"),
            "device-id": (0x43A0).to_bytes(4, "little"),
            "class-code": (0x028000).to_bytes(4, "little"),
            "IOName": "pci14e4,43a0",
        },
        {
            "IORegistryEntryName": "T2COPROC",
            "vendor-id": (0x106B).to_bytes(4, "little"),
            "device-id": (0x1801).to_bytes(4, "little"),
            "class-code": (0x108000).to_bytes(4, "little"),
            "IOName": "pci106b,1801",
        },
    ]
    (bundle_dir / "hardware/ioreg_pci.plist").write_bytes(plistlib.dumps(pci_tree))

    usb_xhci_tree = [
        {
            "IORegistryEntryName": "XHC1@14",
            "IOObjectClass": "AppleUSBXHCIPCI",
            "IORegistryEntryChildren": [
                {
                    "IORegistryEntryName": "HS01",
                    "IOObjectClass": "AppleUSB20XHCIPort",
                    "port": (1).to_bytes(4, "little"),
                    "UsbConnector": 3,
                },
                {
                    "IORegistryEntryName": "SS01",
                    "IOObjectClass": "AppleUSB30XHCIPort",
                    "port": (13).to_bytes(4, "little"),
                    "UsbConnector": 9,
                },
            ],
        }
    ]
    (bundle_dir / "hardware/ioreg_usb_xhci.plist").write_bytes(plistlib.dumps(usb_xhci_tree))

    (bundle_dir / "system/os_and_security.txt").write_text(
        "System Integrity Protection status: disabled.\n"
        "Authenticated Root status: disabled\n"
        "FileVault is Off.\n"
        "boot-args:         keepsyms=1 debug=0x100 -lilubetaall\n"
        "csr-active-config: 03080000\n",
        encoding="utf-8",
    )
    (bundle_dir / "system/dmesg.txt").write_text(
        "GPU Reset detected on AMD FirePro D700\n",
        encoding="utf-8",
    )

    root_manifest = {
        "OpenCore Legacy Patcher": "3.0.0",
        "Time Patched": "2026-11-28 10:00:00",
        "AMD Legacy GCN": True,
        "Modern Wireless": True,
    }
    (bundle_dir / "oclp/root_patch_manifest.plist").write_bytes(plistlib.dumps(root_manifest))
    (bundle_dir / "oclp/oclp_state.txt").write_text(
        "=== /Library/Developer/KDKs ===\n"
        "drwxr-xr-x 3 root wheel 96 Nov 28 10:00 KDK_26.1_25B123.kdk\n"
        "=== /Library/Application Support/Dortania ===\n",
        encoding="utf-8",
    )
    oclp_log = "INFO Starting patch\nERROR Failed to load metallib\n"
    if include_leaks:
        oclp_log += "Path: /Users/alice/Desktop/secret.txt user alice@personal.org\n"
        oclp_log += "ApECID: 0123456789ABCDEF\n"
        oclp_log += "BridgePatcher-Spoofed-SN: C02LEAKSN123\n"
    (bundle_dir / "oclp/logs/OpenCore-Patcher_3.0.0.log").write_text(oclp_log, encoding="utf-8")

    cfg = {
        "PlatformInfo": {
            "Generic": {
                "SystemProductName": "MacPro6,1",
            }
        },
        "Misc": {"Security": {"SecureBootModel": "Disabled"}},
        "NVRAM": {
            "Add": {
                "7C436110-AB2A-4BBB-A880-FE41995C9F82": {
                    "boot-args": "keepsyms=1 debug=0x100",
                    "csr-active-config": b"\x03\x08\x00\x00",
                }
            }
        },
        "Kernel": {
            "Add": [
                {"BundlePath": "Lilu.kext", "Enabled": True},
                {"BundlePath": "WhateverGreen.kext", "Enabled": True},
                {"BundlePath": "Disabled.kext", "Enabled": False},
            ],
            "Block": [
                {"Identifier": "com.apple.driver.AppleTyMCEDriver", "Enabled": True},
                {"Identifier": "com.apple.driver.DisabledBlock", "Enabled": False},
            ],
            "Patch": [
                {"Comment": "T2 Bridge test patch", "Identifier": "kernel", "Enabled": True},
            ],
        },
        "Booter": {
            "Patch": [
                {"Comment": "Skip Board ID check", "Identifier": "Apple", "Enabled": True},
            ],
        },
        "ACPI": {
            "Add": [
                {"Path": "SSDT-PCI.aml", "Enabled": True},
            ]
        },
    }
    if include_leaks:
        cfg["PlatformInfo"]["Generic"]["SystemSerialNumber"] = "C02LEAKED123"
        cfg["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"] = {
            "BridgePatcher-Spoofed-SN": "C02BPSN12345",
        }
    (bundle_dir / "efi/esp_disk0s1/config.plist").write_bytes(plistlib.dumps(cfg))
    (bundle_dir / "efi/esp_disk0s1/opencore-2026-11-29.txt").write_text(
        "00:000 00:000 OC: Booting OpenCore\n"
        "00:120 00:010 OC: Failure loading kext Test.kext - Not Found\n",
        encoding="utf-8",
    )

    (bundle_dir / "logs/diagnostic_reports/kernel-2026-11-29.panic").write_text(
        '{"procName":"kernel","bug_type":"210"}\n'
        'panic(cpu 2 caller 0xffffff8000123456): AMDRadeonX4000 watchdog timeout\n',
        encoding="utf-8",
    )
    (bundle_dir / "logs/unified_filtered/graphics_and_metal.log").write_text(
        "2026-11-29 12:00:01 WindowServer fault during Metal swap\n",
        encoding="utf-8",
    )
    (bundle_dir / "logs/unified_full/unified_boot_full.log").write_text(
        "2026-11-29 12:00:02 full unified log sentinel UNIQUE_NEEDLE_42\n",
        encoding="utf-8",
    )
    (bundle_dir / "offline_target/target_info.txt").write_text("Target System Root: /Volumes/TestOS\n", encoding="utf-8")
    (bundle_dir / "offline_target/oclp_logs/OpenCore-Patcher_offline.log").write_text("INFO offline log\n", encoding="utf-8")
    (bundle_dir / "screenshots/screen_display_1.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 2048)

    return bundle_dir


class TestTriageBundleCLI(unittest.TestCase):
    def setUp(self) -> None:
        self.triage = _load_triage_module()

    def test_triage_single_zip_and_json_output(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            bundle_dir = _build_synthetic_bundle(td_path)
            zip_path = td_path / f"{bundle_dir.name}.zip"
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for p in bundle_dir.rglob("*"):
                    if p.is_file():
                        zf.write(p, p.relative_to(td_path))

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = self.triage.main([str(zip_path), "--json"])
            self.assertEqual(rc, 0)
            report = json.loads(buf.getvalue())
            self.assertEqual(report["manifest"]["host"]["real_model"], "MacPro6,1")
            self.assertEqual(report["root_patches"]["applied_patchsets"], ["AMD Legacy GCN", "Modern Wireless"])
            self.assertEqual(report["kdks"], ["KDK_26.1_25B123.kdk"])
            self.assertEqual(len(report["hardware"]["gpus"]), 1)
            self.assertEqual(report["hardware"]["gpus"][0]["chipset"], "AMD FirePro D700")
            self.assertEqual(len(report["efis"]), 1)
            self.assertEqual(report["efis"][0]["enabled_kexts"], ["Lilu.kext", "WhateverGreen.kext"])
            self.assertEqual(report["efis"][0]["enabled_kernel_blocks"], ["com.apple.driver.AppleTyMCEDriver"])
            self.assertEqual(report["efis"][0]["enabled_kernel_patches"], ["T2 Bridge test patch"])
            self.assertEqual(report["efis"][0]["enabled_booter_patches"], ["Skip Board ID check"])
            self.assertFalse(report["efis"][0]["has_t2_arv_x86legacyap_patch"])
            self.assertTrue(any(d["class"] == "108000" for d in report["hardware"]["pci_devices"]))
            self.assertEqual(len(report["hardware"]["usb_controllers"]), 1)
            self.assertEqual(report["hardware"]["usb_controllers"][0]["key"], "MacPro6,1-XHC1")
            self.assertEqual(len(report["diagnostic_reports"]), 1)
            self.assertIn("watchdog timeout", report["diagnostic_reports"][0]["summary"])
            self.assertEqual(len(report["screenshots"]), 1)

            # Text output renders cleanly without crashing
            text_out = self.triage.render_text_report(report)
            self.assertIn("MacPro6,1", text_out)
            self.assertIn("AMD FirePro D700", text_out)
            self.assertIn("WindowServer resets after sleep", text_out)
            self.assertIn("MacPro6,1-XHC1: HS01=#1(conn=3), SS01=#13(conn=9)", text_out)
            self.assertIn("kernel block: com.apple.driver.AppleTyMCEDriver", text_out)
            self.assertIn("kernel patch: T2 Bridge test patch", text_out)
            self.assertIn("booter patch: Skip Board ID check", text_out)
            self.assertFalse(report["t2_arv"]["warnings"])

            # Verify --usb-out writes valid OCLP AppleUSBHostMergeProperties plist
            usb_out = td_path / "draft_usb.plist"
            with redirect_stdout(io.StringIO()):
                rc = self.triage.main([str(zip_path), "--usb-out", str(usb_out)])
            self.assertEqual(rc, 0)
            self.assertTrue(usb_out.is_file())
            usb_plist = plistlib.loads(usb_out.read_bytes())
            pers = usb_plist["IOKitPersonalities_x86_64"]["MacPro6,1-XHC1"]
            self.assertEqual(pers["IONameMatch"], "XHC1")
            self.assertEqual(pers["IOProviderMergeProperties"]["port-count"], (13).to_bytes(4, "little"))
            self.assertEqual(pers["IOProviderMergeProperties"]["ports"]["SS01"]["UsbConnector"], 9)

    def test_triage_merges_split_zips_and_grep_and_extract(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            bundle_dir = _build_synthetic_bundle(td_path)
            part1 = td_path / f"{bundle_dir.name}-part1-core.zip"
            part2 = td_path / f"{bundle_dir.name}-part2-unified-log.zip"

            with zipfile.ZipFile(part1, "w", zipfile.ZIP_DEFLATED) as z1, zipfile.ZipFile(
                part2, "w", zipfile.ZIP_DEFLATED
            ) as z2:
                for p in bundle_dir.rglob("*"):
                    if not p.is_file():
                        continue
                    rel = p.relative_to(td_path)
                    if "unified_full" in rel.parts:
                        z2.write(p, rel)
                    else:
                        z1.write(p, rel)
                        if rel.name in ("SUMMARY.md", "manifest.json"):
                            z2.write(p, rel)

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = self.triage.main([str(part1), str(part2), "--grep", "UNIQUE_NEEDLE_42"])
            self.assertEqual(rc, 0)
            self.assertIn("unified_boot_full.log", buf.getvalue())

            extract_dir = td_path / "merged"
            with redirect_stdout(io.StringIO()):
                rc = self.triage.main([str(part1), str(part2), "--extract", str(extract_dir)])
            self.assertEqual(rc, 0)
            self.assertTrue((extract_dir / bundle_dir.name / "logs/unified_full/unified_boot_full.log").is_file())
            self.assertTrue((extract_dir / bundle_dir.name / "efi/esp_disk0s1/config.plist").is_file())

    def test_redaction_audit_passes_clean_and_flags_leaks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            clean_dir = _build_synthetic_bundle(td_path / "clean", include_leaks=False)
            leaky_dir = _build_synthetic_bundle(td_path / "leaky", include_leaks=True)

            with self.triage.BundleReader([clean_dir]) as clean_bundle:
                self.assertEqual(self.triage.audit_redaction(clean_bundle), [])

            (leaky_dir / "system/t2_arv_status.txt").write_text(
                '      "MLB" = <43303254455354>\n      "SystemID" = <112233445566>\n',
                encoding="utf-8",
            )
            (leaky_dir / "oclp/bridgepatcher_global_settings.plist").write_text(
                "<plist><dict><key>custom_serial_number</key><string>C02LEAK999</string></dict></plist>\n",
                encoding="utf-8",
            )
            with self.triage.BundleReader([leaky_dir]) as leaky_bundle:
                findings = self.triage.audit_redaction(leaky_bundle)
                rules = {f["rule"] for f in findings}
                self.assertIn("config_plist_key", rules)
                self.assertIn("serial_number", rules)
                self.assertIn("spoofed_serial", rules)
                self.assertIn("hardware_uuid", rules)
                self.assertIn("ap_ecid", rules)
                self.assertIn("email", rules)
                self.assertIn("user_home_path", rules)
                self.assertIn("ioreg_mlb_rom", rules)
                self.assertIn("custom_serial", rules)

    def test_t2_arv_triage_warnings_and_clean_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            bundle_dir = _build_synthetic_bundle(td_path)
            manifest = json.loads((bundle_dir / "manifest.json").read_text(encoding="utf-8"))
            manifest["host"]["real_model"] = "Macmini8,1"
            manifest["host"]["reported_model"] = "Macmini8,1"
            manifest["host"]["macos_version"] = "26.1"
            manifest["host"]["xnu_release"] = "25.1.0"
            (bundle_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

            (bundle_dir / "system/t2_arv_status.txt").write_text(
                "=== T2 Secure Boot & HardwareModel NVRAM (94B73556-2197-4702-82A8-3E1337DAFBFB) ===\n"
                "HardwareModel:         j174ap\n"
                "BridgeOSHardwareModel: j174ap\n"
                "AppleSecureBootPolicy: 2 (%02)\n"
                "ApECID:                present ([REDACTED])\n"
                "=== IODeviceTree:/chosen (ARV & Coprocessor) ===\n"
                '      "apple-coprocessor-version" = <00000200>\n'
                "=== Live Preboot OS.dmg.root_hash.*.im4m Manifests ===\n"
                "-rw-r--r-- 1 root wheel 3658 Nov 6 00:17 /System/Volumes/Preboot/UUID/usr/standalone/OS.dmg.root_hash.x86legacyap.im4m\n"
                "=== Read-Only boot.efi SBGMFNS Pattern Check ===\n"
                "/System/Library/CoreServices/boot.efi: matches=1 offsets=0x19a8\n",
                encoding="utf-8",
            )

            cfg = plistlib.loads((bundle_dir / "efi/esp_disk0s1/config.plist").read_bytes())
            cfg["PlatformInfo"]["Generic"]["SystemProductName"] = "Macmini8,1"
            cfg["Kernel"]["Add"].append({"BundlePath": "T2TahoeFixup.kext", "MinKernel": "25.0.0", "Enabled": True})
            (bundle_dir / "efi/esp_disk0s1/config.plist").write_bytes(plistlib.dumps(cfg))
            (bundle_dir / "efi/esp_disk0s1/inventory.txt").write_text(
                "=== Kexts & Versions ===\n"
                "  Lilu.kext | 1.7.0 | as.vit9696.Lilu\n"
                "  T2TahoeFixup.kext | 1.0.26 | org.bridgepatcher.T2TahoeFixup\n",
                encoding="utf-8",
            )
            (bundle_dir / "efi/esp_disk0s1/opencore-2026-11-29.txt").write_text(
                "00:000 00:000 OCS: Missing key HideVerbose, context <Drivers>!\n"
                "00:010 00:010 OCS: Missing key HideVerbose, context <Drivers>!\n"
                "00:020 00:010 AAPL: #[EB.H.IS|!] Err(0xE) <- RT.GV boot-signature 7C436110-AB2A-4BBB-A880-FE41995C9F82\n"
                "00:030 00:010 OCVAR: Setting NVRAM 4D1EDE05-38C7-4A6A-9CC6-4BCCA8B38C14:BridgeOSHardwareModel - Security Violation\n"
                "00:040 00:010 AAPL: #[EB|SB:SBGMFNS] j174ap.im4m\n"
                "00:050 00:010 AAPL: #[EB.RH.LRH|P!] Err(0xE) <- EB.LD.LF\n",
                encoding="utf-8",
            )
            (bundle_dir / "logs/diagnostic_reports/kernel-2026-11-29.panic").write_text(
                "panic(cpu 0): apfs_vfsop_mount failed: Need authenticator (81) The global payload bytes pointer is NULL\n",
                encoding="utf-8",
            )

            with self.triage.BundleReader([bundle_dir]) as b:
                report = self.triage.build_triage_report(b)
                self.assertEqual(self.triage.audit_redaction(b), [])

            t2 = report["t2_arv"]
            self.assertTrue(t2["is_dropped_t2"])
            self.assertTrue(t2["is_tahoe"])
            self.assertEqual(t2["hardware_model"], "j174ap")
            self.assertFalse(t2["has_x86legacyap_booter_patch"])
            self.assertTrue(t2["arv_signals"])
            # Confirm duplicate OCS lines collapsed to 1 and OCVAR Security Violation surfaced
            oc_sigs = report["efis"][0]["opencore_signals"]
            self.assertEqual(sum("OCS: Missing key" in s for s in oc_sigs), 1)
            self.assertTrue(any("Security Violation" in s for s in oc_sigs))
            self.assertFalse(any("RT.GV boot-signature" in s for s in t2["arv_signals"]))
            self.assertTrue(any("EB.RH.LRH" in s for s in t2["arv_signals"]))
            warn_codes = {w["code"] for w in t2["warnings"]}
            self.assertEqual(
                warn_codes,
                {
                    "missing_x86legacyap_booter_patch",
                    "missing_native_im4m",
                    "nonzero_secure_boot_policy",
                    "t2tahoefixup_img4_hook_risk",
                },
            )
            t2_warn_msgs = {w["code"]: w["message"] for w in t2["warnings"]}
            self.assertIn("v1.0.26", t2_warn_msgs["t2tahoefixup_img4_hook_risk"])
            text_out = self.triage.render_text_report(report)
            self.assertIn("T2 ARV / Root-Hash Triage:", text_out)
            self.assertIn("WARNING [missing_x86legacyap_booter_patch]:", text_out)

            # T2TahoeFixup > 1.0.26 clears t2tahoefixup_img4_hook_risk while fixed Booter patch + policy=0 clear error warnings
            cfg["Booter"]["Patch"].append(
                {
                    "Arch": "x86_64",
                    "Comment": "Redirect T2 ARV root-hash manifest to x86legacyap",
                    "Enabled": True,
                    "Replace": self.triage.T2_ARV_REPLACE_PAYLOAD,
                }
            )
            (bundle_dir / "efi/esp_disk0s1/config.plist").write_bytes(plistlib.dumps(cfg))
            (bundle_dir / "efi/esp_disk0s1/inventory.txt").write_text(
                "=== Kexts & Versions ===\n"
                "  Lilu.kext | 1.7.0 | as.vit9696.Lilu\n"
                "  T2TahoeFixup.kext | 1.0.27 | org.bridgepatcher.T2TahoeFixup\n",
                encoding="utf-8",
            )
            # Dual-boot Preboot: Sequoia has j174ap.im4m, ACTIVE Tahoe lacks j174ap.im4m -> must still flag missing_native_im4m
            (bundle_dir / "system/t2_arv_status.txt").write_text(
                "=== T2 Secure Boot & HardwareModel NVRAM (94B73556-2197-4702-82A8-3E1337DAFBFB) ===\n"
                "HardwareModel:         j174ap\n"
                "BridgeOSHardwareModel: j174ap\n"
                "AppleSecureBootPolicy: 0 (%00)\n"
                "ApECID:                present ([REDACTED])\n"
                "=== IODeviceTree:/chosen (ARV & Coprocessor) ===\n"
                '      "apple-coprocessor-version" = <00000200>\n'
                '      "apfs-preboot-uuid" = <"TAHOE-UUID-2222">\n'
                "=== Live Preboot OS.dmg.root_hash.*.im4m Manifests ===\n"
                "--- Preboot Volume: SEQUOIA-UUID-1111 (macOS 15.7 24G1) ---\n"
                "-rw-r--r-- 1 root wheel 3627 Jul 17 2024 /System/Volumes/Preboot/SEQUOIA-UUID-1111/usr/standalone/OS.dmg.root_hash.j174ap.im4m\n"
                "--- Preboot Volume: TAHOE-UUID-2222 (macOS 26.1 25B123) ---\n"
                "-rw-r--r-- 1 root wheel 3658 Nov 6 00:17 /System/Volumes/Preboot/TAHOE-UUID-2222/usr/standalone/OS.dmg.root_hash.x86legacyap.im4m\n"
                "=== Read-Only boot.efi SBGMFNS Pattern Check ===\n"
                "/System/Library/CoreServices/boot.efi: matches=1 offsets=0x19a8\n",
                encoding="utf-8",
            )
            with self.triage.BundleReader([bundle_dir]) as b:
                fixed_report = self.triage.build_triage_report(b)
            fixed_codes = {w["code"] for w in fixed_report["t2_arv"]["warnings"]}
            self.assertTrue(fixed_report["t2_arv"]["has_x86legacyap_booter_patch"])
            self.assertEqual(fixed_codes, {"missing_native_im4m"})

    def test_nont2_x86legacyap_and_offline_bridgepatcher_efi(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            bundle_dir = _build_synthetic_bundle(td_path)
            (bundle_dir / "system/t2_arv_status.txt").write_text(
                "=== T2 Secure Boot & HardwareModel NVRAM (94B73556-2197-4702-82A8-3E1337DAFBFB) ===\n"
                "HardwareModel:         x86legacyap\n"
                "BridgeOSHardwareModel: (not set)\n"
                "AppleSecureBootPolicy: 0 (%00)\n"
                "ApECID:                present ([REDACTED])\n"
                "=== IODeviceTree:/chosen (ARV & Coprocessor) ===\n"
                '      "apfs-preboot-uuid" = <"UUID-1111">\n'
                "=== Live Preboot OS.dmg.root_hash.*.im4m Manifests ===\n"
                "--- Preboot Volume: UUID-1111 (macOS 26.7.3 25G342) ---\n"
                "-rw-r--r-- 1 root wheel 3658 Nov 6 00:17 /System/Volumes/Preboot/UUID-1111/usr/standalone/OS.dmg.root_hash.x86legacyap.im4m\n",
                encoding="utf-8",
            )
            with self.triage.BundleReader([bundle_dir]) as b:
                nont2_report = self.triage.build_triage_report(b)
            self.assertFalse(nont2_report["t2_arv"]["is_any_t2"])
            self.assertFalse(nont2_report["t2_arv"]["is_dropped_t2"])
            self.assertEqual(nont2_report["t2_arv"]["warnings"], [])

            # Non-T2 host inspecting a BridgePatcher Macmini8,1 EFI (SMBIOS=iMac20,1, BridgePatcher-Model=Macmini8,1)
            cfg = plistlib.loads((bundle_dir / "efi/esp_disk0s1/config.plist").read_bytes())
            cfg["PlatformInfo"]["Generic"]["SystemProductName"] = "iMac20,1"
            cfg["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"] = {
                "BridgePatcher-Model": "Macmini8,1",
            }
            cfg["Kernel"]["Add"].append({"BundlePath": "T2TahoeFixup.kext", "Enabled": True})
            (bundle_dir / "efi/esp_disk0s1/config.plist").write_bytes(plistlib.dumps(cfg))
            with self.triage.BundleReader([bundle_dir]) as b:
                bp_report = self.triage.build_triage_report(b)
            self.assertFalse(bp_report["t2_arv"]["is_any_t2"])
            self.assertTrue(bp_report["t2_arv"]["efi_targets_dropped_t2"])
            bp_codes = {w["code"] for w in bp_report["t2_arv"]["warnings"]}
            self.assertEqual(
                bp_codes,
                {"missing_x86legacyap_booter_patch", "t2tahoefixup_img4_hook_risk", "t2tahoefixup_minkernel_too_low"},
            )

            # MacBookPro15,1 EFI injecting headless 0x3E9B0006 + T2TahoeFixup MinKernel=20.0.0 -> flags both;
            # removing DeviceProperties override + bumping MinKernel to 25.0.0 clears them.
            cfg["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"]["BridgePatcher-Model"] = "MacBookPro15,1"
            cfg["Booter"]["Patch"].append(
                {
                    "Comment": "Redirect T2 ARV root-hash manifest to x86legacyap",
                    "Enabled": True,
                    "Replace": self.triage.T2_ARV_REPLACE_PAYLOAD,
                }
            )
            cfg["Kernel"]["Add"] = [
                k if k["BundlePath"] != "T2TahoeFixup.kext" else {"BundlePath": "T2TahoeFixup.kext", "MinKernel": "20.0.0", "Enabled": True}
                for k in cfg["Kernel"]["Add"]
            ]
            cfg["DeviceProperties"] = {
                "Add": {
                    "PciRoot(0x0)/Pci(0x2,0x0)": {
                        "AAPL,ig-platform-id": bytes.fromhex("06009b3e"),
                        "framebuffer-con0-type": bytes.fromhex("00000000"),
                    }
                }
            }
            (bundle_dir / "efi/esp_disk0s1/config.plist").write_bytes(plistlib.dumps(cfg))
            with self.triage.BundleReader([bundle_dir]) as b:
                mbp15_bad = self.triage.build_triage_report(b)
            bad_codes = {w["code"] for w in mbp15_bad["t2_arv"]["warnings"]}
            self.assertIn("headless_igpu_override", bad_codes)
            self.assertIn("t2tahoefixup_minkernel_too_low", bad_codes)

            cfg["DeviceProperties"] = {"Add": {}}
            cfg["Kernel"]["Add"] = [
                k if k["BundlePath"] != "T2TahoeFixup.kext" else {"BundlePath": "T2TahoeFixup.kext", "MinKernel": "25.0.0", "Enabled": True}
                for k in cfg["Kernel"]["Add"]
            ]
            (bundle_dir / "efi/esp_disk0s1/config.plist").write_bytes(plistlib.dumps(cfg))
            with self.triage.BundleReader([bundle_dir]) as b:
                mbp15_fixed = self.triage.build_triage_report(b)
            fixed_codes = {w["code"] for w in mbp15_fixed["t2_arv"]["warnings"]}
            self.assertNotIn("headless_igpu_override", fixed_codes)
            self.assertNotIn("t2tahoefixup_minkernel_too_low", fixed_codes)

    def test_t2_sep_datahub_smbios_and_t2tahoefixup_110_checks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            bundle_dir = _build_synthetic_bundle(td_path)
            manifest = json.loads((bundle_dir / "manifest.json").read_text(encoding="utf-8"))
            manifest["host"]["real_model"] = "Macmini8,1"
            manifest["host"]["reported_model"] = "Macmini8,1"
            manifest["host"]["macos_version"] = "26.7.3"
            manifest["host"]["xnu_release"] = "25.4.0"
            manifest["host"]["bridge_os_version"] = "24.16.6005.0.0,0"
            (bundle_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

            # Case 1: Clean T2TahoeFixup 1.1.0 + DataHub=False + apple-coprocessor-version=<00000200> + All Preboot scan
            (bundle_dir / "system/t2_arv_status.txt").write_text(
                "=== T2 Secure Boot & HardwareModel NVRAM (94B73556-2197-4702-82A8-3E1337DAFBFB) ===\n"
                "HardwareModel:         j174ap\n"
                "BridgeOSHardwareModel: j174ap\n"
                "AppleSecureBootPolicy: 0 (%00)\n"
                "ApECID:                present ([REDACTED])\n"
                "=== IODeviceTree:/chosen (ARV & Boot) ===\n"
                '      "apfs-preboot-uuid" = <"11111111-2222-3333-4444-555555555555">\n'
                "=== IODeviceTree:/efi/platform (Coprocessor & DataHub) ===\n"
                "apple-coprocessor-version: <00000200>\n"
                '      "apple-coprocessor-version" = <00000200>\n'
                "=== All APFS Preboot Volumes (Read-Only Scan) ===\n"
                "--- Preboot Volume: 11111111-2222-3333-4444-555555555555 (macOS 26.7.3 25G123, device disk1s2) ---\n"
                "-rw-r--r-- 1 root wheel 3658 Dec  6 10:00 /tmp/pb/usr/standalone/OS.dmg.root_hash.j174ap.im4m\n"
                "/tmp/pb/System/Library/CoreServices/boot.efi: matches=1 offsets=0x19a8\n",
                encoding="utf-8",
            )
            (bundle_dir / "oclp/bridgepatcher_global_settings.plist").write_bytes(
                plistlib.dumps({"serial_settings": "None", "t2_installer_workaround": False})
            )
            import zlib
            compressed_panic = zlib.compress(b"panic(cpu 0): test nvram panic info line\n")
            (bundle_dir / "system/nvram.txt").write_text(
                "7C436110-AB2A-4BBB-A880-FE41995C9F82:aapl,panic-info\t"
                + "".join(f"%{b:02x}" for b in compressed_panic)
                + "\n",
                encoding="utf-8",
            )

            cfg = plistlib.loads((bundle_dir / "efi/esp_disk0s1/config.plist").read_bytes())
            cfg["PlatformInfo"]["Automatic"] = False
            cfg["PlatformInfo"]["UpdateDataHub"] = False
            cfg["PlatformInfo"]["Generic"]["SystemProductName"] = "Macmini8,1"
            cfg["UEFI"] = {"ProtocolOverrides": {"DataHub": False}}
            cfg["Booter"] = {"Patch": [{"Comment": "Redirect T2 ARV root-hash manifest to x86legacyap", "Enabled": True}]}
            cfg["Kernel"]["Add"] = [
                {"BundlePath": "Lilu.kext", "Enabled": True},
                {"BundlePath": "T2TahoeFixup.kext", "MinKernel": "25.0.0", "Enabled": True},
            ]
            (bundle_dir / "efi/esp_disk0s1/config.plist").write_bytes(plistlib.dumps(cfg))
            (bundle_dir / "efi/esp_disk0s1/inventory.txt").write_text(
                "=== Kexts & Versions ===\n"
                "  Lilu.kext | 1.7.2 | as.vit9696.Lilu\n"
                "  T2TahoeFixup.kext | 1.1.0 | org.bridgepatcher.T2TahoeFixup\n",
                encoding="utf-8",
            )

            with self.triage.BundleReader([bundle_dir]) as b:
                report = self.triage.build_triage_report(b)
            self.assertEqual(report["t2_arv"]["warnings"], [])
            self.assertEqual(report["t2_arv"]["bridge_os_version"], "24.16.6005.0.0,0")
            self.assertEqual(report["patcher_settings"].get("serial_settings"), "None")
            self.assertIn("test nvram panic info line", report["nvram_panic_info"])
            self.assertIn(
                "OS.dmg.root_hash.j174ap.im4m",
                report["t2_arv"]["preboot_volumes"]["11111111-2222-3333-4444-555555555555"]["manifests"],
            )

            # Case 2: DataHub override + missing coprocessor version + empty SystemProductName + _sep_enabled=0 + 1.0.26 workaround
            (bundle_dir / "system/t2_arv_status.txt").write_text(
                "=== T2 Secure Boot & HardwareModel NVRAM (94B73556-2197-4702-82A8-3E1337DAFBFB) ===\n"
                "HardwareModel:         j174ap\n"
                "AppleSecureBootPolicy: 0 (%00)\n"
                "=== IODeviceTree:/efi/platform (Coprocessor & DataHub) ===\n"
                "apple-coprocessor-version: (missing)\n",
                encoding="utf-8",
            )
            (bundle_dir / "system/t2_boot_signals.txt").write_text(
                "[    0.639203]: AppleCredentialManager: initImpl: eosDeviceType=0, useOptionalSEP=NO.\n"
                '[    0.639662]: "AppleKeyStore":pid:0,:513: _sep_enabled = 0\n'
                "[  127.475655]: _aks_unwrap_media_noclass:141: AKS fv_unwrap_media_key failed (aks_id = 0)\n",
                encoding="utf-8",
            )
            cfg["UEFI"]["ProtocolOverrides"]["DataHub"] = True
            cfg["PlatformInfo"]["Automatic"] = True
            cfg["PlatformInfo"]["Generic"]["SystemProductName"] = ""
            cfg["Kernel"]["Patch"] = [
                {"Identifier": "com.apple.security.AppleImage4", "Comment": "Temporary T2TahoeFixup 1.0.26 ARV workaround", "Enabled": True}
            ]
            (bundle_dir / "efi/esp_disk0s1/config.plist").write_bytes(plistlib.dumps(cfg))
            (bundle_dir / "efi/esp_disk0s1/inventory.txt").write_text(
                "=== Kexts & Versions ===\n"
                "  Lilu.kext | 1.7.2 | as.vit9696.Lilu\n"
                "  T2TahoeFixup.kext | 1.0.26 | org.bridgepatcher.T2TahoeFixup\n",
                encoding="utf-8",
            )

            with self.triage.BundleReader([bundle_dir]) as b:
                report2 = self.triage.build_triage_report(b)
            codes2 = {w["code"]: w["severity"] for w in report2["t2_arv"]["warnings"]}
            self.assertEqual(codes2.get("t2_datahub_override_wipes_sep"), "error")
            self.assertEqual(codes2.get("missing_coprocessor_version"), "error")
            self.assertEqual(codes2.get("aks_sep_disabled"), "error")
            self.assertEqual(codes2.get("empty_smbios_with_automatic"), "error")
            self.assertEqual(codes2.get("t2tahoefixup_img4_workaround_active"), "info")
            self.assertNotIn("t2tahoefixup_img4_hook_risk", codes2)
            self.assertTrue(report2["t2_arv"]["sep_signals"])

            text_report2 = self.triage.render_text_report(report2)
            self.assertIn("ProtocolOverrides.DataHub=True", text_report2)
            self.assertIn("iBridge Firmware: 24.16.6005.0.0,0", text_report2)
            self.assertIn("t2_datahub_override_wipes_sep", text_report2)

    def test_coprocessor_version_fallback_from_ioreg_devicetree_plist(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            bundle_dir = _build_synthetic_bundle(td_path)
            manifest = json.loads((bundle_dir / "manifest.json").read_text(encoding="utf-8"))
            manifest["host"]["real_model"] = "Macmini8,1"
            manifest["host"]["reported_model"] = "Macmini8,1"
            (bundle_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

            dt_tree = [
                {
                    "IORegistryEntryName": "efi",
                    "IORegistryEntryChildren": [
                        {
                            "IORegistryEntryName": "platform",
                            "apple-coprocessor-version": (0x20000).to_bytes(4, "little"),
                        }
                    ],
                }
            ]
            (bundle_dir / "hardware/ioreg_devicetree.plist").write_bytes(plistlib.dumps(dt_tree))
            with self.triage.BundleReader([bundle_dir]) as b:
                report = self.triage.build_triage_report(b)
            self.assertEqual(report["t2_arv"]["apple_coprocessor_version"], "<00000200>")
            self.assertFalse(any(w["code"] == "missing_coprocessor_version" for w in report["t2_arv"]["warnings"]))


@unittest.skipUnless(sys.platform == "darwin", "Collector script tests require macOS zsh and system utilities")
class TestCollectorScriptMacOS(unittest.TestCase):
    def setUp(self) -> None:
        self.triage = _load_triage_module()

    def test_zsh_syntax_valid(self) -> None:
        res = subprocess.run(["/bin/zsh", "-n", str(COLLECTOR_SCRIPT)], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, msg=res.stderr)

    def test_end_to_end_collector_offline_efi_attach_and_redaction(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            out_dir = td_path / "out"
            out_dir.mkdir()

            # Synthetic EFI with sensitive SMBIOS + NVRAM secrets + OpenCore log
            mock_efi = td_path / "mock_efi"
            (mock_efi / "EFI/OC/Kexts/Lilu.kext/Contents").mkdir(parents=True)
            (mock_efi / "EFI/OC/ACPI").mkdir(parents=True)
            (mock_efi / "EFI/OC/Drivers").mkdir(parents=True)
            (mock_efi / "EFI/OC/Tools").mkdir(parents=True)
            (mock_efi / "EFI/OC/Kexts/Lilu.kext/Contents/Info.plist").write_bytes(
                plistlib.dumps(
                    {
                        "CFBundleIdentifier": "as.vit9696.Lilu",
                        "CFBundleShortVersionString": "1.7.0",
                    }
                )
            )
            mock_cfg = {
                "PlatformInfo": {
                    "Generic": {
                        "SystemProductName": "MacPro6,1",
                        "SystemSerialNumber": "C02SECRET999",
                        "MLB": "C02SECRETMLB99999",
                        "SystemUUID": "AAAAAAAA-BBBB-CCCC-DDDD-EEEEEEEEEEEE",
                        "ROM": b"\x11\x22\x33\x44\x55\x66",
                    }
                },
                "Misc": {"Security": {"SecureBootModel": "Disabled"}},
                "NVRAM": {
                    "Add": {
                        "4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102": {
                            "OCLP-Spoofed-SN": "C02SPOOF123",
                            "OCLP-Spoofed-MLB": "C02SPOOFMLB",
                            "BridgePatcher-Spoofed-SN": "C02BPSPOOF12",
                            "BridgePatcher-Spoofed-MLB": "C02BPSPOOFMLB1234",
                        },
                        "7C436110-AB2A-4BBB-A880-FE41995C9F82": {
                            "boot-args": "-v keepsyms=1",
                            "fmm-mobileme-token-FMM": b"secret-token-bytes",
                        },
                    }
                },
                "Kernel": {"Add": [{"BundlePath": "Lilu.kext", "Enabled": True}]},
            }
            (mock_efi / "EFI/OC/config.plist").write_bytes(plistlib.dumps(mock_cfg))
            (mock_efi / "opencore-2026-11-29-120000.txt").write_text(
                "00:000 OC: Booting from /Users/testvictim/Desktop/EFI\n"
                "00:010 OC: Contact testvictim@example.org MAC aa:bb:cc:dd:ee:ff\n"
                "00:020 OC: Shared settings /Users/Shared/.com.dortania.opencore-legacy-patcher.plist\n",
                encoding="utf-8",
            )

            # Synthetic offline target macOS volume with sensitive data
            mock_target = td_path / "MockMacOS"
            (mock_target / "System/Library/CoreServices").mkdir(parents=True)
            (mock_target / "Users/testvictim/Library/Logs/Dortania").mkdir(parents=True)
            (mock_target / "Library/Logs/DiagnosticReports").mkdir(parents=True)
            (mock_target / "private/var/log").mkdir(parents=True)
            (mock_target / "System/Library/CoreServices/SystemVersion.plist").write_bytes(
                plistlib.dumps({"ProductVersion": "26.1", "ProductBuildVersion": "25B123"})
            )
            (mock_target / "System/Library/CoreServices/OpenCore-Legacy-Patcher.plist").write_bytes(
                plistlib.dumps({"OpenCore Legacy Patcher": "3.0.0", "AMD Legacy GCN": True})
            )
            (mock_target / "System/Library/CoreServices/BridgePatcher.plist").write_bytes(
                plistlib.dumps({"BridgePatcher": "4.0.0", "Intel Skylake": True})
            )
            (mock_target / "Users/Shared").mkdir(parents=True)
            (mock_target / "Users/Shared/.com.bridgepatcher.bridgepatcher.plist").write_bytes(
                plistlib.dumps(
                    {
                        "serial_settings": "None",
                        "custom_serial_number": "C02CUSTOMLEAK",
                        "custom_board_serial_number": "C02CUSTOMMLBLEAK1",
                    }
                )
            )
            (mock_target / "Library/Logs/DiagnosticReports/ProxiedDevice-Bridge").mkdir(parents=True)
            (mock_target / "Library/Logs/DiagnosticReports/ProxiedDevice-Bridge/ResetCounter-mock.ips").write_text(
                "BridgeOS reset counter test\n",
                encoding="utf-8",
            )
            (mock_target / "private/var/db/PanicReporter").mkdir(parents=True)
            (mock_target / "private/var/db/PanicReporter/panic-mock.ips").write_text(
                "PanicReporter mock\n",
                encoding="utf-8",
            )
            (mock_target / "Users/testvictim/Library/Logs/Dortania/OpenCore-Patcher_3.0.0.log").write_text(
                "ERROR Failed to mount /Users/testvictim/Downloads/KDK.pkg\n"
                "Serial Number (system): C02VICTIMSERIAL\n"
                "Hardware UUID: 99999999-8888-7777-6666-555555555555\n"
                "Computer Name: Victim's MacBook\n"
                "ApECID: 0123456789FEDCBA\n"
                "User Name: Test Victim (testvictim)\n"
                "Current Network Information:\n"
                "          MySecretHomeWiFi:\n"
                "            PHY Mode: 802.11ac\n"
                "            Channel: 36\n"
                "Shared path /Users/Shared/keep_me.plist\n",
                encoding="utf-8",
            )
            (mock_target / "Library/Logs/DiagnosticReports/kernel-mock.panic").write_text(
                "panic(cpu 0 caller 0xffffff80001): Mock kernel panic for testvictim@private.net\n",
                encoding="utf-8",
            )
            (mock_target / "Library/Logs/DiagnosticReports/BridgeOS-mock.log").write_text(
                "BridgeOS error on /Users/testvictim/Desktop\n",
                encoding="utf-8",
            )
            (mock_target / "Library/Logs/DiagnosticReports/SEP-mock.log").write_text(
                "AppleSEPManager timeout\n",
                encoding="utf-8",
            )
            (mock_target / "private/var/log/install.log").write_text(
                "Nov 29 12:00:00 installer: SSID=HomeWiFiSecret Passphrase=SuperSecretPassword\n",
                encoding="utf-8",
            )

            # Synthetic panic photo attachment
            mock_photo = td_path / "panic_photo.png"
            mock_photo.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x01" * 128)

            res = subprocess.run(
                [
                    "/bin/zsh",
                    str(COLLECTOR_SCRIPT),
                    "--non-interactive",
                    "--no-sudo",
                    "--no-screenshots",
                    "--no-unified-log",
                    "--no-reveal",
                    "--out",
                    str(out_dir),
                    "--efi",
                    str(mock_efi),
                    "--target",
                    str(mock_target),
                    "--attach",
                    str(mock_photo),
                    "--stage",
                    "Booting macOS (pre-login / kernel panic)",
                    "--note",
                    "Tested by testvictim@private.net at /Users/testvictim/test",
                ],
                capture_output=True,
                text=True,
                timeout=120,
            )
            self.assertEqual(res.returncode, 0, msg=f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}")

            zips = list(out_dir.glob("oclp-diag-*.zip"))
            self.assertEqual(len(zips), 1, msg=f"Expected 1 zip, got {zips}")

            with self.triage.BundleReader(zips) as bundle:
                manifest = json.loads(bundle.read_text("manifest.json"))
                self.assertEqual(manifest["schema_version"], 1)
                self.assertEqual(manifest["collector_version"], "1.0.5")
                self.assertEqual(manifest["issue"]["stage"], "Booting macOS (pre-login / kernel panic)")
                self.assertNotIn("testvictim", manifest["issue"]["note"])
                self.assertIn("[REDACTED_EMAIL]", manifest["issue"]["note"])
                self.assertIn("/Users/[REDACTED]", manifest["issue"]["note"])

                # Verify sanitized config.plist removed all sensitive SMBIOS/NVRAM keys
                efi_cfgs = [f for f in bundle.list_files("efi/") if f.endswith("config.plist")]
                self.assertTrue(efi_cfgs)
                sanitized_cfg = bundle.read_plist(efi_cfgs[0])
                generic = sanitized_cfg["PlatformInfo"]["Generic"]
                for key in ("SystemSerialNumber", "MLB", "SystemUUID", "ROM"):
                    self.assertNotIn(key, generic)
                self.assertEqual(generic["SystemProductName"], "MacPro6,1")
                self.assertNotIn("OCLP-Spoofed-SN", sanitized_cfg["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"])
                self.assertNotIn("OCLP-Spoofed-MLB", sanitized_cfg["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"])
                self.assertNotIn("BridgePatcher-Spoofed-SN", sanitized_cfg["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"])
                self.assertNotIn("BridgePatcher-Spoofed-MLB", sanitized_cfg["NVRAM"]["Add"]["4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102"])
                self.assertEqual(
                    sanitized_cfg["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["fmm-mobileme-token-FMM"],
                    b"",
                )

                # Verify IORegistry XML dumps are still valid plists and contain zero real platform serials
                for xml_rel in (
                    "hardware/ioreg_pci.plist",
                    "hardware/ioreg_devicetree.plist",
                    "hardware/ioreg_usb_xhci.plist",
                    "hardware/ioreg_usb_xhci_all.plist",
                    "hardware/ioreg_usb_hosts.plist",
                    "hardware/ioreg_usb_devices.plist",
                ):
                    raw_xml = bundle.read_bytes(xml_rel)
                    self.assertIsNotNone(raw_xml, msg=f"Missing {xml_rel}")
                    if raw_xml.strip():
                        parsed = plistlib.loads(raw_xml)
                        self.assertIsNotNone(parsed)

                t2_arv_txt = bundle.read_text("system/t2_arv_status.txt")
                self.assertIn("=== T2 Secure Boot & HardwareModel NVRAM", t2_arv_txt)
                self.assertIn("=== IODeviceTree:/chosen (ARV & Boot) ===", t2_arv_txt)
                self.assertIn("=== IODeviceTree:/efi/platform (Coprocessor & DataHub) ===", t2_arv_txt)
                self.assertIn("apple-coprocessor-version:", t2_arv_txt)
                self.assertIn("=== Live Preboot OS.dmg.root_hash.*.im4m Manifests ===", t2_arv_txt)
                self.assertIn("=== Read-Only boot.efi SBGMFNS Pattern Check ===", t2_arv_txt)
                if Path("/System/Library/CoreServices/boot.efi").is_file():
                    self.assertIn("/System/Library/CoreServices/boot.efi: matches=1", t2_arv_txt)

                t2_ioreg = bundle.read_text("hardware/ioreg_t2_bridge.txt")
                self.assertIn("=== ioreg class: BridgeAudioCommunication ===", t2_ioreg)
                self.assertIn("=== ioreg class: AppleCredentialManager ===", t2_ioreg)

                off_diag_files = [Path(f).name for f in bundle.list_files("offline_target/diagnostic_reports/")]
                self.assertIn("BridgeOS-mock.log", off_diag_files)
                self.assertIn("SEP-mock.log", off_diag_files)
                self.assertIn("ProxiedDevice-Bridge_ResetCounter-mock.ips", off_diag_files)
                self.assertIn("PanicReporter_panic-mock.ips", off_diag_files)

                bp_settings = bundle.read_plist("offline_target/bridgepatcher_global_settings.plist")
                self.assertIsInstance(bp_settings, dict)
                self.assertEqual(bp_settings.get("serial_settings"), "None")
                self.assertEqual(bp_settings.get("custom_serial_number"), "[REDACTED]")
                self.assertEqual(bp_settings.get("custom_board_serial_number"), "[REDACTED]")
                self.assertIsNotNone(bundle.read_plist("offline_target/bridgepatcher_root_patch_manifest.plist"))

                # Verify offline target redaction preserved /Users/Shared while scrubbing secrets
                off_log = bundle.read_text("offline_target/oclp_logs/OpenCore-Patcher_3.0.0.log")
                self.assertIn("/Users/Shared/keep_me.plist", off_log)
                self.assertIn("/Users/[REDACTED]/Downloads/KDK.pkg", off_log)
                self.assertNotIn("C02VICTIMSERIAL", off_log)
                self.assertNotIn("99999999-8888-7777-6666-555555555555", off_log)
                self.assertNotIn("Victim's MacBook", off_log)
                self.assertNotIn("Test Victim", off_log)
                self.assertNotIn("MySecretHomeWiFi", off_log)
                self.assertNotIn("0123456789FEDCBA", off_log)

                off_var = bundle.read_text("offline_target/var_log/install.log")
                self.assertNotIn("HomeWiFiSecret", off_var)
                self.assertNotIn("SuperSecretPassword", off_var)

                oc_log = [f for f in bundle.list_files("efi/") if f.endswith("opencore-2026-11-29-120000.txt")][0]
                oc_text = bundle.read_text(oc_log)
                self.assertIn("/Users/Shared/.com.dortania.opencore-legacy-patcher.plist", oc_text)
                self.assertNotIn("aa:bb:cc:dd:ee:ff", oc_text)
                self.assertNotIn("testvictim", oc_text)

                # Verify attached image captured
                shots = [f for f in bundle.list_files("screenshots/") if f.endswith(".png")]
                self.assertEqual(len(shots), 1)

                # Verify zero unredacted sensitive identifiers leaked anywhere in the live bundle
                findings = self.triage.audit_redaction(bundle)
                self.assertEqual(findings, [], msg=f"Redaction audit findings: {findings}")

    def test_split_default_and_no_split_flag(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            out_single = td_path / "out_single"
            out_split = td_path / "out_split"
            out_single.mkdir()
            out_split.mkdir()

            # Attach an incompressible 2 MB random blob: --no-split keeps ONE zip, --split-mb 1 splits cleanly
            big_img = td_path / "big_capture.png"
            big_img.write_bytes(os.urandom(2 * 1024 * 1024))

            res_single = subprocess.run(
                [
                    "/bin/zsh",
                    str(COLLECTOR_SCRIPT),
                    "--non-interactive",
                    "--no-sudo",
                    "--no-screenshots",
                    "--no-unified-log",
                    "--no-reveal",
                    "--no-split",
                    "--attach",
                    str(big_img),
                    "--out",
                    str(out_single),
                ],
                capture_output=True,
                text=True,
                timeout=120,
            )
            self.assertEqual(res_single.returncode, 0, msg=f"STDOUT:\n{res_single.stdout}\nSTDERR:\n{res_single.stderr}")
            single_zips = sorted(out_single.glob("oclp-diag-*.zip"))
            self.assertEqual(len(single_zips), 1, msg=f"Expected single zip with --no-split, got {single_zips}")

            res_split = subprocess.run(
                [
                    "/bin/zsh",
                    str(COLLECTOR_SCRIPT),
                    "--non-interactive",
                    "--no-sudo",
                    "--no-screenshots",
                    "--no-unified-log",
                    "--no-reveal",
                    "--split-mb",
                    "1",
                    "--attach",
                    str(big_img),
                    "--out",
                    str(out_split),
                ],
                capture_output=True,
                text=True,
                timeout=120,
            )
            self.assertEqual(res_split.returncode, 0, msg=f"STDOUT:\n{res_split.stdout}\nSTDERR:\n{res_split.stderr}")
            zips = sorted(out_split.glob("oclp-diag-*.zip"))
            names = [z.name for z in zips]
            self.assertTrue(any("part1-core.zip" in n for n in names), msg=f"Expected split parts, got {names}")
            self.assertTrue(any("part3-screenshots.zip" in n for n in names), msg=f"Expected screenshots part, got {names}")

            # Verify triage_bundle.py cleanly reads the merged split zips
            report_buf = io.StringIO()
            with redirect_stdout(report_buf):
                rc = self.triage.main([str(z) for z in zips] + ["--json"])
            self.assertEqual(rc, 0)
            report = json.loads(report_buf.getvalue())
            self.assertEqual(len(report["screenshots"]), 1)


if __name__ == "__main__":
    unittest.main()
