"""Tests for .github/scripts/update_t2_assets.py."""

import importlib.util
import io
import pathlib
import unittest
import zipfile

REPO = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = REPO / ".github" / "scripts" / "update_t2_assets.py"
_spec = importlib.util.spec_from_file_location("update_t2_assets", SCRIPT)
mod = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(mod)


class UpdateT2AssetsTests(unittest.TestCase):
    def test_is_stable_version_tag_skips_rc_and_beta(self):
        self.assertEqual(mod.is_stable_version_tag("v1.2.1"), "1.2.1")
        self.assertIsNone(mod.is_stable_version_tag("v1.2.2-rc.1"))
        self.assertIsNone(mod.is_stable_version_tag("v1.2.1-test.1"))
        self.assertTrue(mod.is_newer("1.2.1", "1.2.0"))
        self.assertFalse(mod.is_newer("1.2.0", "1.2.0"))

    def test_verify_and_validate_kext_zip_enforces_checksum_and_layout(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("T2TahoeFixup.kext/Contents/Info.plist", "<plist/>")
            zf.writestr("T2TahoeFixup.kext/Contents/MacOS/T2TahoeFixup", b"\xcf\xfa\xed\xfe")
        data = buf.getvalue()
        digest = mod.sha256_bytes(data)

        self.assertEqual(
            mod.verify_and_validate_kext_zip(
                "T2TahoeFixup-1.2.1-Release.zip",
                data,
                {"T2TahoeFixup-1.2.1-Release.zip": digest},
                "T2TahoeFixup.kext",
                True,
                f"sha256:{digest}",
            ),
            digest,
        )

        with self.assertRaises(ValueError):
            mod.verify_and_validate_kext_zip(
                "T2TahoeFixup-1.2.1-Release.zip",
                data,
                {"T2TahoeFixup-1.2.1-Release.zip": "0" * 64},
                "T2TahoeFixup.kext",
                True,
            )

        inj_buf = io.BytesIO()
        with zipfile.ZipFile(inj_buf, "w") as zf:
            zf.writestr("T2WLANInjector.kext/Contents/Info.plist", "<plist/>")
        inj_data = inj_buf.getvalue()
        inj_sha = mod.sha256_bytes(inj_data)
        self.assertEqual(
            mod.verify_and_validate_kext_zip(
                "T2WLANInjector-1.2.1.zip",
                inj_data,
                {"T2WLANInjector-1.2.1.zip": inj_sha},
                "T2WLANInjector.kext",
                False,
            ),
            inj_sha,
        )

    def test_replace_version_tokens_updates_all_three_bundles(self):
        sample = "T2TahoeFixup 1.2.0, T2WLANInjector & T2WLANHashstore 1.2.0, T2WLANInjector 1.2.0, T2WLANHashstore 1.2.0"
        updated = mod.replace_version_tokens(sample, "1.2.0", "1.2.1")
        self.assertNotIn("1.2.0", updated)
        self.assertIn("T2TahoeFixup 1.2.1", updated)
        self.assertIn("T2WLANInjector & T2WLANHashstore 1.2.1", updated)


if __name__ == "__main__":
    unittest.main()
