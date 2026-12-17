"""Unit tests for the dropped-T2 ARV root-hash x86legacyap Booter patch."""

import copy
import plistlib
import shutil
import tempfile
import unittest
from pathlib import Path

try:
    from tests._linux_stubs import install_linux_stubs_if_needed
except ModuleNotFoundError:
    from _linux_stubs import install_linux_stubs_if_needed

install_linux_stubs_if_needed()

from opencore_legacy_patcher import constants
from opencore_legacy_patcher.datasets import smbios_data
from opencore_legacy_patcher.efi_builder import build
from opencore_legacy_patcher.efi_builder.security import BuildSecurity


REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_TEMPLATE = REPO_ROOT / "payloads/Config/config.plist"
PATCH_COMMENT = "Redirect T2 ARV root-hash manifest to x86legacyap"

DROPPED_T2_MODELS = (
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
)

NATIVE_TAHOE_T2_MODELS = (
    "MacBookPro16,1",
    "MacBookPro16,2",
    "MacBookPro16,4",
    "iMac20,1",
    "iMac20,2",
    "MacPro7,1",
)


def _find_patch(cfg: dict) -> dict:
    matches = [
        entry
        for entry in cfg.get("Booter", {}).get("Patch", [])
        if entry.get("Comment") == PATCH_COMMENT
    ]
    assert len(matches) == 1, f"Expected 1 patch entry named {PATCH_COMMENT!r}, found {len(matches)}"
    return matches[0]


class TestT2ARVBooterPatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.base_config = plistlib.loads(CONFIG_TEMPLATE.read_bytes())

    def _run_security(self, model: str) -> dict:
        c = constants.Constants()
        c.custom_model = model
        c.kexts_path.mkdir(parents=True, exist_ok=True)
        try:
            cfg = copy.deepcopy(self.base_config)
            BuildSecurity(model, c, cfg)
            return cfg
        finally:
            shutil.rmtree(c.build_path, ignore_errors=True)

    def test_template_patch_definition(self) -> None:
        patch = _find_patch(self.base_config)
        self.assertFalse(patch["Enabled"])
        self.assertEqual(patch["Arch"], "x86_64")
        self.assertEqual(patch["Identifier"], "Apple")
        self.assertEqual(patch["Count"], 1)
        self.assertEqual(len(patch["Find"]), 28)
        self.assertEqual(len(patch["Mask"]), 28)
        self.assertEqual(len(patch["Replace"]), 28)
        self.assertEqual(patch["ReplaceMask"], b"")

    def test_enabled_for_all_dropped_t2_and_forces_t2_secure_boot_disabled(self) -> None:
        for model in DROPPED_T2_MODELS:
            self.assertIn(model, smbios_data.smbios_dictionary)
            cfg = self._run_security(model)
            self.assertEqual(cfg["Misc"]["Security"]["SecureBootModel"], "Disabled")
            self.assertEqual(cfg["Misc"]["Security"]["DmgLoading"], "Any")
            self.assertEqual(cfg["Misc"]["Security"]["ApECID"], 0)
            self.assertEqual(
                cfg["NVRAM"]["Add"]["7C436110-AB2A-4BBB-A880-FE41995C9F82"]["csr-active-config"],
                b"\x00\x00\x00\x00",
            )
            self.assertTrue(_find_patch(cfg)["Enabled"], msg=f"Expected patch enabled for {model}")

    def test_native_tahoe_t2_and_non_t2_models_are_rejected_by_builder(self) -> None:
        for model in (*NATIVE_TAHOE_T2_MODELS, "iMac19,1", "MacBookPro14,1", "Mac15,3"):
            with tempfile.TemporaryDirectory() as tmp:
                c = constants.Constants()
                c.current_path = Path(tmp)
                c.custom_model = model
                with self.assertRaises(ValueError):
                    build.BuildOpenCore(model, c)

    def test_pattern_matches_host_boot_efi_uniquely(self) -> None:
        boot_efi = Path("/System/Library/CoreServices/boot.efi")
        if not boot_efi.is_file():
            self.skipTest("/System/Library/CoreServices/boot.efi not present")

        patch = _find_patch(self.base_config)
        find = patch["Find"]
        mask = patch["Mask"]
        blob = boot_efi.read_bytes()
        n = len(find)
        masked_find = bytes(f & m for f, m in zip(find, mask))
        hits = []
        anchor = find[:14]
        start = 0
        while True:
            idx = blob.find(anchor, start)
            if idx == -1 or idx + n > len(blob):
                break
            if all((blob[idx + j] & mask[j]) == masked_find[j] for j in range(n)):
                hits.append(idx)
            start = idx + 1
        self.assertEqual(len(hits), 1, msg=f"Expected 1 SBGMFNS hit in {boot_efi}, got {hits}")


if __name__ == "__main__":
    unittest.main()
