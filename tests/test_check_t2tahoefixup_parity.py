"""Tests for .github/scripts/check_t2tahoefixup_parity.py."""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / ".github" / "scripts" / "check_t2tahoefixup_parity.py"

_spec = importlib.util.spec_from_file_location("check_t2tahoefixup_parity", SCRIPT)
assert _spec and _spec.loader
parity = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(parity)


def _write_matching_trees(oclp: Path, fixup: Path) -> None:
    (oclp / "opencore_legacy_patcher" / "datasets").mkdir(parents=True)
    (oclp / "opencore_legacy_patcher" / "efi_builder").mkdir(parents=True)
    (fixup / "wifi" / "manifests").mkdir(parents=True)
    (fixup / "src").mkdir(parents=True)
    (fixup / "scripts").mkdir(parents=True)

    sha = "a" * 64
    (fixup / "wifi" / "manifests" / "c-4355-s-c1.json").write_text(
        json.dumps(
            {
                "schema": "t2-wlan-hashstore-v1",
                "count": 1,
                "entries": [{"relpath": "C-4355__s-C1/hawaii.trx", "sha256": sha, "size": 1024}],
            }
        ),
        encoding="utf-8",
    )
    (oclp / "opencore_legacy_patcher" / "datasets" / "t2_wifi_data.py").write_text(
        f'T2_WIFI_VERIFIED_MANIFESTS: dict = {{"C-4355__s-C1": {{"hawaii.trx": ("{sha}", 1024)}}}}\n'
        f'T2_WIFI_VERIFIED_MANIFEST_REVISIONS: dict = {{"C-4355__s-C1": {{"Baseline": {{"hawaii.trx": ("{sha}", 1024)}}}}}}\n',
        encoding="utf-8",
    )
    (oclp / "opencore_legacy_patcher" / "datasets" / "model_array.py").write_text(
        'T2TahoeDroppedMacs = ["MacBookAir8,1", "iMacPro1,1"]\n'
        'T2NativeTahoeMacs = ["MacPro7,1"]\n',
        encoding="utf-8",
    )
    (oclp / "opencore_legacy_patcher" / "efi_builder" / "misc.py").write_text(
        '_T2_DEAD_BOOT_ARGS = frozenset(("-t2tahoeforce", "-wegoff"))\n',
        encoding="utf-8",
    )
    (fixup / "src" / "t2_config.cpp").write_text(
        'const char *const kDroppedBoardIds[] = {\n'
        '  "Mac-827FAC58A8FDFA22", // MacBookAir8,1\n'
        '  "Mac-7BA5B2D9E42DDD94", // iMacPro1,1\n'
        '  nullptr\n};\n'
        'constexpr NativeTahoeModel kNativeTahoeModels[] = {\n'
        '  { "MacPro7,1", "Mac-27AD2F918AE68F61" },\n};\n',
        encoding="utf-8",
    )
    (fixup / "scripts" / "verify_kext.py").write_text(
        'BOOT_ARGS = ["-t2tahoeforce", "-t2dbg", "-t2novfs"]\n',
        encoding="utf-8",
    )


class T2TahoeFixupParityTests(unittest.TestCase):
    def test_matching_trees_pass(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            oclp = Path(td) / "oclp"
            fixup = Path(td) / "fixup"
            _write_matching_trees(oclp, fixup)
            self.assertEqual(parity.check_parity(oclp, fixup), [])

    def test_detects_wifi_sha_drift(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            oclp = Path(td) / "oclp"
            fixup = Path(td) / "fixup"
            _write_matching_trees(oclp, fixup)
            mf = fixup / "wifi" / "manifests" / "c-4355-s-c1.json"
            data = json.loads(mf.read_text(encoding="utf-8"))
            data["entries"][0]["sha256"] = "b" * 64
            mf.write_text(json.dumps(data), encoding="utf-8")

            problems = parity.check_parity(oclp, fixup)
            self.assertTrue(any("wifi-manifest-missing-in-oclp" in p for p in problems))
            self.assertTrue(any("wifi-revision-missing-in-fixup" in p for p in problems))

    def test_detects_model_and_boot_arg_drift(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            oclp = Path(td) / "oclp"
            fixup = Path(td) / "fixup"
            _write_matching_trees(oclp, fixup)
            (oclp / "opencore_legacy_patcher" / "datasets" / "model_array.py").write_text(
                'T2TahoeDroppedMacs = ["MacBookAir8,1"]\nT2NativeTahoeMacs = ["MacPro7,1"]\n',
                encoding="utf-8",
            )
            (oclp / "opencore_legacy_patcher" / "efi_builder" / "misc.py").write_text(
                '_T2_DEAD_BOOT_ARGS = frozenset(("-t2tahoeforce", "-t2dbg"))\n',
                encoding="utf-8",
            )
            problems = parity.check_parity(oclp, fixup)
            self.assertTrue(any("dropped-models-mismatch" in p for p in problems))
            self.assertTrue(any("boot-arg-conflict" in p and "-t2dbg" in p for p in problems))

    def test_sync_tracking_issue_opens_updates_and_closes(self) -> None:
        calls: list[tuple[str, str]] = []

        def fake_req(method: str, url: str, token: str, payload: dict | None = None):
            calls.append((method, url))
            if method == "GET":
                return []
            return {"number": 42}

        with mock.patch.object(parity, "_gh_request", side_effect=fake_req):
            res = parity.sync_tracking_issue("cook0001/T2-OCLP-RnD", "tok", ["drift-1"])
        self.assertEqual(res, "opened #42")
        self.assertEqual(calls[-1][0], "POST")

        close_calls: list[tuple[str, str]] = []

        def fake_close(method: str, url: str, token: str, payload: dict | None = None):
            close_calls.append((method, url))
            if method == "GET":
                return [{"number": 42, "body": f"{parity.TRACKER_MARKER}\nold"}]
            return {"number": 42}

        with mock.patch.object(parity, "_gh_request", side_effect=fake_close):
            res = parity.sync_tracking_issue("cook0001/T2-OCLP-RnD", "tok", [])
        self.assertEqual(res, "closed #42")
        self.assertTrue(any(m == "PATCH" for m, _ in close_calls))


if __name__ == "__main__":
    unittest.main()
