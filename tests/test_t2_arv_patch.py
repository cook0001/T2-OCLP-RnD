"""Unit tests for the dropped-T2 ARV root-hash x86legacyap Booter patch."""

import copy
import importlib
import plistlib
import shutil
import sys
import types
import unittest
from pathlib import Path


def _install_linux_stubs_if_needed() -> None:
    """Provide minimal stubs for macOS-only or optional third-party modules on Linux CI."""

    def _ensure_stub(name: str, setup=None) -> types.ModuleType:
        existing = sys.modules.get(name)
        if existing is not None:
            return existing
        try:
            return importlib.import_module(name)
        except ImportError:
            mod = types.ModuleType(name)
            if setup:
                setup(mod)
            sys.modules[name] = mod
            return mod

    def _setup_objc(mod: types.ModuleType) -> None:
        mod.loadBundleFunctions = lambda *args, **kwargs: None
        mod.loadBundleVariables = lambda *args, **kwargs: None

    def _setup_cf(mod: types.ModuleType) -> None:
        mod.CFRelease = lambda *args, **kwargs: None
        mod.kCFAllocatorDefault = object()

    def _setup_foundation(mod: types.ModuleType) -> None:
        class _NSBundle:
            @staticmethod
            def bundleWithIdentifier_(_identifier: str):
                return object()

        mod.NSBundle = _NSBundle

    def _setup_pyobjc_tools(mod: types.ModuleType) -> None:
        conv = types.ModuleType("PyObjCTools.Conversion")
        conv.pythonCollectionFromPropertyList = lambda x: x
        conv.propertyListFromPythonCollection = lambda x: x
        mod.Conversion = conv
        sys.modules["PyObjCTools.Conversion"] = conv

    def _setup_sip(mod: types.ModuleType) -> None:
        class _SipXnu:
            def get_sip_status(self):
                return types.SimpleNamespace(value=0)

        mod.SipXnu = _SipXnu

    def _setup_requests(mod: types.ModuleType) -> None:
        class _RequestException(Exception):
            pass

        exceptions = types.ModuleType("requests.exceptions")
        exceptions.Timeout = _RequestException
        exceptions.TooManyRedirects = _RequestException
        exceptions.ConnectionError = _RequestException
        exceptions.HTTPError = _RequestException
        adapters = types.ModuleType("requests.adapters")
        adapters.HTTPAdapter = type("HTTPAdapter", (), {"__init__": lambda self, *args, **kwargs: None})
        mod.__path__ = []
        mod.exceptions = exceptions
        mod.adapters = adapters
        mod.Session = type("Session", (), {"mount": lambda self, *args, **kwargs: None})
        mod.Response = type("Response", (), {})
        mod.get = lambda *args, **kwargs: None
        mod.head = lambda *args, **kwargs: None
        sys.modules["requests.exceptions"] = exceptions
        sys.modules["requests.adapters"] = adapters

    _ensure_stub("objc", _setup_objc)
    _ensure_stub("CoreFoundation", _setup_cf)
    _ensure_stub("Foundation", _setup_foundation)
    _ensure_stub("PyObjCTools", _setup_pyobjc_tools)
    _ensure_stub("py_sip_xnu", _setup_sip)
    _ensure_stub("requests", _setup_requests)


_install_linux_stubs_if_needed()

from opencore_legacy_patcher import constants
from opencore_legacy_patcher.datasets import smbios_data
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

    def _run_security(self, model: str, *, secure_status: bool = False, sip_status: bool = True) -> dict:
        c = constants.Constants()
        c.custom_model = model
        c.secure_status = secure_status
        c.sip_status = sip_status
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
            for secure_flag in (False, True):
                cfg = self._run_security(model, secure_status=secure_flag)
                self.assertEqual(cfg["Misc"]["Security"]["SecureBootModel"], "Disabled")
                self.assertEqual(cfg["Misc"]["Security"]["DmgLoading"], "Any")
                self.assertEqual(cfg["Misc"]["Security"]["ApECID"], 0)
                self.assertTrue(_find_patch(cfg)["Enabled"], msg=f"Expected patch enabled for {model}")

    def test_disabled_for_native_tahoe_t2_and_non_t2_models(self) -> None:
        for model in NATIVE_TAHOE_T2_MODELS:
            cfg = self._run_security(model, secure_status=True)
            self.assertEqual(cfg["Misc"]["Security"]["SecureBootModel"], "Disabled")
            self.assertEqual(cfg["Misc"]["Security"]["DmgLoading"], "Any")
            self.assertEqual(cfg["Misc"]["Security"]["ApECID"], 0)
            self.assertFalse(_find_patch(cfg)["Enabled"], msg=f"Expected patch disabled for {model}")
        for model in ("iMac19,1", "MacBookPro14,1"):
            cfg = self._run_security(model, secure_status=False)
            self.assertFalse(_find_patch(cfg)["Enabled"], msg=f"Expected patch disabled for {model}")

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
