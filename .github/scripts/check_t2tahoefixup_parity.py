#!/usr/bin/env python3
"""check_t2tahoefixup_parity.py: verify T2-OCLP-RnD stays in sync with cook0001/T2TahoeFixup.

Checks:
  1. Dropped Wi-Fi SHA-256 + byte-size manifests in t2_wifi_data.py match
     T2TahoeFixup/wifi/manifests/*.json 1-to-1 in both directions.
  2. Dropped and native Tahoe T2 model lists in model_array.py match
     T2TahoeFixup/src/t2_config.cpp (kDroppedBoardIds comments & kNativeTahoeModels).
  3. _T2_DEAD_BOOT_ARGS in efi_builder/misc.py does not accidentally scrub active
     T2TahoeFixup boot-args from scripts/verify_kext.py (other than explicitly
     intended safety scrubs such as -t2tahoeforce).

Usage:
  check_t2tahoefixup_parity.py --oclp-root DIR --fixup-root DIR [--sync-issue]
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

TRACKER_MARKER = "<!-- t2tahoefixup-parity-tracker -->"
TRACKER_TITLE = "Cross-repo drift: T2-OCLP-RnD vs T2TahoeFixup parity check failed"
INTENTIONALLY_SCRUBBED_FIXUP_ARGS = frozenset({"-t2tahoeforce"})


def _eval_assigned_literal(path: Path, target_name: str) -> Any:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id == target_name:
            assert node.value is not None
            return ast.literal_eval(node.value)
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == target_name:
                    return ast.literal_eval(node.value)
    raise ValueError(f"{path}: missing literal assignment for {target_name}")


def _extract_dead_boot_args(misc_py: Path) -> set[str]:
    text = misc_py.read_text(encoding="utf-8")
    match = re.search(r"_T2_DEAD_BOOT_ARGS\s*=\s*frozenset\(\s*([(\[{][\s\S]*?[)\]}])\s*\)", text)
    if not match:
        raise ValueError(f"{misc_py}: missing _T2_DEAD_BOOT_ARGS definition")
    parsed = ast.literal_eval(match.group(1))
    return {str(item) for item in parsed}


def _load_fixup_wifi_manifests(fixup_root: Path) -> dict[str, tuple[str, dict[str, tuple[str, int]]]]:
    manifests_dir = fixup_root / "wifi" / "manifests"
    if not manifests_dir.is_dir():
        raise ValueError(f"{manifests_dir}: directory not found")
    result: dict[str, tuple[str, dict[str, tuple[str, int]]]] = {}
    for mf_path in sorted(manifests_dir.glob("*.json")):
        data = json.loads(mf_path.read_text(encoding="utf-8"))
        entries: dict[str, tuple[str, int]] = {}
        subdir: str | None = None
        for entry in data.get("entries", []):
            relpath = str(entry["relpath"])
            if "/" not in relpath:
                raise ValueError(f"{mf_path}: invalid relpath {relpath!r}")
            sd, filename = relpath.split("/", 1)
            if subdir is not None and subdir != sd:
                raise ValueError(f"{mf_path}: mixed firmware subdirs {subdir!r} and {sd!r}")
            subdir = sd
            entries[filename] = (str(entry["sha256"]).lower(), int(entry["size"]))
        if subdir is None or not entries:
            raise ValueError(f"{mf_path}: empty manifest")
        result[mf_path.name] = (subdir, entries)
    return result


def _parse_fixup_models(t2_config_cpp: Path) -> tuple[set[str], set[str]]:
    text = t2_config_cpp.read_text(encoding="utf-8")
    dropped_match = re.search(r"kDroppedBoardIds\[\]\s*=\s*\{([\s\S]*?)\};", text)
    if not dropped_match:
        raise ValueError(f"{t2_config_cpp}: missing kDroppedBoardIds")
    dropped = set(re.findall(r"//\s*([A-Za-z]+\d+,\d+)", dropped_match.group(1)))

    native_match = re.search(r"kNativeTahoeModels\[\]\s*=\s*\{([\s\S]*?)\};", text)
    if not native_match:
        raise ValueError(f"{t2_config_cpp}: missing kNativeTahoeModels")
    native = set(re.findall(r'\{\s*"([A-Za-z]+\d+,\d+)"', native_match.group(1)))
    return dropped, native


def _parse_fixup_boot_args(verify_kext_py: Path) -> set[str]:
    boot_args = _eval_assigned_literal(verify_kext_py, "BOOT_ARGS")
    return {str(arg) for arg in boot_args if str(arg).startswith("-t2")}


def check_parity(oclp_root: Path, fixup_root: Path) -> list[str]:
    problems: list[str] = []

    wifi_data_py = oclp_root / "opencore_legacy_patcher" / "datasets" / "t2_wifi_data.py"
    model_array_py = oclp_root / "opencore_legacy_patcher" / "datasets" / "model_array.py"
    misc_py = oclp_root / "opencore_legacy_patcher" / "efi_builder" / "misc.py"

    t2_config_cpp = fixup_root / "src" / "t2_config.cpp"
    verify_kext_py = fixup_root / "scripts" / "verify_kext.py"

    fixup_manifests = _load_fixup_wifi_manifests(fixup_root)
    oclp_revisions: dict[str, dict[str, dict[str, tuple[str, int]]]] = _eval_assigned_literal(
        wifi_data_py, "T2_WIFI_VERIFIED_MANIFEST_REVISIONS"
    )
    oclp_baseline: dict[str, dict[str, tuple[str, int]]] = _eval_assigned_literal(
        wifi_data_py, "T2_WIFI_VERIFIED_MANIFESTS"
    )

    normalized_oclp_revs: list[tuple[str, str, dict[str, tuple[str, int]]]] = []
    for subdir, rev_map in oclp_revisions.items():
        for rev_label, entries in rev_map.items():
            norm_entries = {fn: (sha.lower(), int(sz)) for fn, (sha, sz) in entries.items()}
            normalized_oclp_revs.append((subdir, rev_label, norm_entries))

    # 1a. Every T2TahoeFixup manifest must be present in T2-OCLP-RnD revisions.
    for mf_name, (fixup_sd, fixup_entries) in fixup_manifests.items():
        if not any(sd == fixup_sd and entries == fixup_entries for sd, _, entries in normalized_oclp_revs):
            problems.append(
                f"wifi-manifest-missing-in-oclp: T2TahoeFixup/wifi/manifests/{mf_name} "
                f"({fixup_sd}, {len(fixup_entries)} files) has no exact match in "
                "T2_WIFI_VERIFIED_MANIFEST_REVISIONS"
            )

    # 1b. Every T2-OCLP-RnD revision must match a T2TahoeFixup manifest (otherwise T2WLANHashstore rejects it).
    for sd, rev_label, entries in normalized_oclp_revs:
        if not any(fixup_sd == sd and fixup_entries == entries for fixup_sd, fixup_entries in fixup_manifests.values()):
            problems.append(
                f"wifi-revision-missing-in-fixup: T2-OCLP-RnD {sd} / {rev_label!r} "
                f"({len(entries)} files) does not match any manifest in T2TahoeFixup/wifi/manifests/"
            )

    # 1c. Every baseline manifest in T2_WIFI_VERIFIED_MANIFESTS must also match a T2TahoeFixup manifest.
    for sd, entries in oclp_baseline.items():
        norm_entries = {fn: (sha.lower(), int(sz)) for fn, (sha, sz) in entries.items()}
        if not any(fixup_sd == sd and fixup_entries == norm_entries for fixup_sd, fixup_entries in fixup_manifests.values()):
            problems.append(
                f"wifi-baseline-missing-in-fixup: T2_WIFI_VERIFIED_MANIFESTS[{sd!r}] "
                "does not match any manifest in T2TahoeFixup/wifi/manifests/"
            )

    # 2. Dropped & native Tahoe T2 model tables must match exactly.
    oclp_dropped = set(_eval_assigned_literal(model_array_py, "T2TahoeDroppedMacs"))
    oclp_native = set(_eval_assigned_literal(model_array_py, "T2NativeTahoeMacs"))
    fixup_dropped, fixup_native = _parse_fixup_models(t2_config_cpp)

    if oclp_dropped != fixup_dropped:
        problems.append(
            "dropped-models-mismatch: "
            f"only_in_oclp={sorted(oclp_dropped - fixup_dropped)} "
            f"only_in_fixup={sorted(fixup_dropped - oclp_dropped)}"
        )
    if oclp_native != fixup_native:
        problems.append(
            "native-models-mismatch: "
            f"only_in_oclp={sorted(oclp_native - fixup_native)} "
            f"only_in_fixup={sorted(fixup_native - oclp_native)}"
        )

    # 3. _T2_DEAD_BOOT_ARGS must not scrub active T2TahoeFixup boot-args unintentionally.
    dead_args = _extract_dead_boot_args(misc_py)
    fixup_t2_args = _parse_fixup_boot_args(verify_kext_py)
    unexpected_scrub = sorted((dead_args & fixup_t2_args) - INTENTIONALLY_SCRUBBED_FIXUP_ARGS)
    if unexpected_scrub:
        problems.append(
            f"boot-arg-conflict: _T2_DEAD_BOOT_ARGS scrubs active T2TahoeFixup boot-arg(s): {unexpected_scrub}"
        )

    return problems


def _gh_request(method: str, url: str, token: str, payload: dict[str, Any] | None = None) -> Any:
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "T2-OCLP-RnD-parity-check",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def sync_tracking_issue(repo: str, token: str, problems: list[str], run_url: str = "") -> str:
    issues = _gh_request(
        "GET",
        f"https://api.github.com/repos/{repo}/issues?state=open&per_page=100",
        token,
    )
    existing = next(
        (iss for iss in issues if "pull_request" not in iss and TRACKER_MARKER in (iss.get("body") or "")),
        None,
    )

    if not problems:
        if existing is not None:
            num = existing["number"]
            note = "Cross-repo parity between `T2-OCLP-RnD` and `T2TahoeFixup` is restored. Closing automatically."
            if run_url:
                note += f"\n\nVerified in: {run_url}"
            _gh_request("POST", f"https://api.github.com/repos/{repo}/issues/{num}/comments", token, {"body": note})
            _gh_request("PATCH", f"https://api.github.com/repos/{repo}/issues/{num}", token, {"state": "closed"})
            return f"closed #{num}"
        return "none"

    bullet_lines = "\n".join(f"- `{p}`" for p in problems)
    body = (
        f"{TRACKER_MARKER}\n"
        "Automated parity check detected drift between `cook0001/T2-OCLP-RnD` and `cook0001/T2TahoeFixup`:\n\n"
        f"{bullet_lines}\n"
    )
    if run_url:
        body += f"\nWorkflow run: {run_url}\n"

    if existing is None:
        created = _gh_request(
            "POST",
            f"https://api.github.com/repos/{repo}/issues",
            token,
            {"title": TRACKER_TITLE, "body": body},
        )
        return f"opened #{created['number']}"

    num = existing["number"]
    if (existing.get("body") or "").strip() != body.strip():
        _gh_request("PATCH", f"https://api.github.com/repos/{repo}/issues/{num}", token, {"body": body})
        return f"updated #{num}"
    return f"unchanged #{num}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--oclp-root", type=Path, required=True, help="Path to T2-OCLP-RnD checkout")
    parser.add_argument("--fixup-root", type=Path, required=True, help="Path to T2TahoeFixup checkout")
    parser.add_argument("--sync-issue", action="store_true", help="Open/update/close deduplicated drift issue")
    args = parser.parse_args()

    try:
        problems = check_parity(args.oclp_root.resolve(), args.fixup_root.resolve())
    except (OSError, ValueError, SyntaxError, json.JSONDecodeError) as exc:
        print(f"::error::Parity check failed to run: {exc}", file=sys.stderr)
        return 2

    if args.sync_issue:
        token = os.environ.get("GH_TOKEN", "").strip()
        repo = os.environ.get("TARGET_REPO", "").strip()
        run_url = os.environ.get("GITHUB_RUN_URL", "").strip()
        if not token or not repo:
            print("::error::--sync-issue requires GH_TOKEN and TARGET_REPO", file=sys.stderr)
            return 2
        action = sync_tracking_issue(repo, token, problems, run_url=run_url)
        print(f"Tracking issue sync: {action}")

    if problems:
        for problem in problems:
            print(f"DRIFT: {problem}", file=sys.stderr)
        return 1

    print("OK - T2-OCLP-RnD and T2TahoeFixup Wi-Fi manifests, model tables, and boot-args are in sync")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
