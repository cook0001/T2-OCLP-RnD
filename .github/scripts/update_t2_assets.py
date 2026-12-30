#!/usr/bin/env python3
"""Update pinned T2TahoeFixup / T2WLAN kext bundles in T2-OCLP-RnD.

Polls cook0001/T2TahoeFixup for the latest stable release, verifies exact
SHA-256 digests against SHA256SUMS.txt and GitHub release asset digests,
validates kext archive layout, replaces payloads/Kexts/T2/*.zip, and syncs
version references across constants, notices, credits, docs, and tests.

Never auto-merges; changes are tested and opened as a draft PR by the workflow.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import tempfile
import urllib.request
import zipfile
from typing import Any

T2_FIXUP_REPO = "cook0001/T2TahoeFixup"

VERSION_FILES = (
    "THIRD-PARTY-NOTICES.txt",
    "ci_tooling/build_modules/package.py",
    "docs/LICENSE.md",
    "docs/MODELS.md",
    "opencore_legacy_patcher/wx_gui/credits.html",
    "README.md",
    "tests/test_t2_support.py",
)


def parse_semver(ver: str) -> tuple[int, ...]:
    nums = [int(n) for n in re.findall(r"\d+", ver.strip().lstrip("vV").split("-", 1)[0])]
    return tuple(nums) if nums else (0,)


def is_newer(candidate: str, current: str) -> bool:
    a, b = parse_semver(candidate), parse_semver(current)
    width = max(len(a), len(b))
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


def is_stable_version_tag(tag: str) -> str | None:
    raw = tag.strip()
    low = raw.lower()
    if any(tok in low for tok in ("-test", "-rc", "-beta", "-alpha", "-arm64", "staging-")):
        return None
    ver = raw.lstrip("vV")
    if not re.fullmatch(r"\d+\.\d+(?:\.\d+)*", ver):
        return None
    return ver


def parse_sha256sums(text: str) -> dict[str, str]:
    sums: dict[str, str] = {}
    for line in text.splitlines():
        m = re.match(r"^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$", line)
        if m:
            sums[pathlib.PurePosixPath(m.group(2).strip()).name] = m.group(1).lower()
    return sums


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().lower()


def verify_and_validate_kext_zip(
    filename: str,
    data: bytes,
    sums_map: dict[str, str],
    bundle_name: str,
    require_macho: bool,
    github_digest: str = "",
) -> str:
    actual = sha256_bytes(data)
    expected = sums_map.get(filename)
    if not expected:
        raise ValueError(f"Checksum missing for {filename} in SHA256SUMS.txt")
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch for {filename}: expected {expected}, got {actual}")
    if github_digest.startswith("sha256:"):
        gh_expected = github_digest.removeprefix("sha256:").lower()
        if actual != gh_expected:
            raise ValueError(f"GitHub digest mismatch for {filename}: expected {gh_expected}, got {actual}")

    prefix = f"{bundle_name}/"
    stem = bundle_name.removesuffix(".kext")
    info_plist = f"{prefix}Contents/Info.plist"
    macho = f"{prefix}Contents/MacOS/{stem}"

    with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
        tmp.write(data)
        tmp_path = pathlib.Path(tmp.name)

    try:
        names: set[str] = set()
        with zipfile.ZipFile(tmp_path, "r") as zf:
            for info in zf.infolist():
                name = info.filename
                if name.startswith("/") or ".." in pathlib.PurePosixPath(name).parts:
                    raise ValueError(f"Unsafe zip entry path: {name}")
                if ((info.external_attr >> 16) & 0o170000) == 0o120000:
                    raise ValueError(f"Refusing symlink inside archive: {name}")
                if not name.startswith(prefix):
                    raise ValueError(f"Unexpected entry outside {prefix} in {filename}: {name}")
                names.add(name)
        if info_plist not in names:
            raise ValueError(f"{filename} missing {info_plist}")
        if require_macho and macho not in names:
            raise ValueError(f"{filename} missing {macho}")
    finally:
        tmp_path.unlink(missing_ok=True)

    return actual


def replace_version_tokens(text: str, old_ver: str, new_ver: str) -> str:
    out = text
    for label in ("T2TahoeFixup", "T2WLANInjector", "T2WLANHashstore"):
        out = out.replace(f"{label} {old_ver}", f"{label} {new_ver}")
    out = out.replace(
        f"T2WLANInjector & T2WLANHashstore {old_ver}",
        f"T2WLANInjector & T2WLANHashstore {new_ver}",
    )
    return out


def gh_json(url: str, token: str) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "patchcraft-t2-oclp-asset-updater",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "patchcraft-t2-oclp-asset-updater"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def find_asset(release: dict[str, Any], filename: str) -> dict[str, Any] | None:
    for asset in release.get("assets") or []:
        if str(asset.get("name") or "") == filename:
            return asset
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".", help="Path to T2-OCLP-RnD repo root")
    parser.add_argument("--dry-run", action="store_true", help="Check available updates without modifying files")
    parser.add_argument("--summary-out", default="", help="Optional markdown summary output path")
    args = parser.parse_args()

    repo_root = pathlib.Path(args.root).resolve()
    constants_path = repo_root / "opencore_legacy_patcher" / "constants.py"
    constants_text = constants_path.read_text(encoding="utf-8")

    m = re.search(r"self\.t2tahoefixup_version\s*(?::\s*str)?\s*=\s*['\"]([^'\"]+)['\"]", constants_text)
    if not m:
        raise RuntimeError("Could not find self.t2tahoefixup_version in constants.py")
    cur_ver = m.group(1).strip()

    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    releases = gh_json(f"https://api.github.com/repos/{T2_FIXUP_REPO}/releases?per_page=20", token)

    target_rel: dict[str, Any] | None = None
    target_ver = ""
    for rel in releases:
        if rel.get("draft") or rel.get("prerelease"):
            continue
        ver = is_stable_version_tag(str(rel.get("tag_name") or ""))
        if not ver:
            continue
        if is_newer(ver, cur_ver):
            target_rel = rel
            target_ver = ver
        break

    if not target_rel:
        if args.summary_out:
            pathlib.Path(args.summary_out).write_text("No newer stable T2TahoeFixup release available.\n", encoding="utf-8")
        print(json.dumps({"dry_run": args.dry_run, "changed": False, "current_version": cur_ver}, indent=2))
        return 0

    sums_asset = find_asset(target_rel, "SHA256SUMS.txt")
    if not sums_asset:
        raise RuntimeError(f"T2TahoeFixup {target_ver} release missing SHA256SUMS.txt")
    sums_map = parse_sha256sums(download_bytes(sums_asset["browser_download_url"]).decode("utf-8"))

    bundle_specs = (
        (f"T2TahoeFixup-{target_ver}-Release.zip", f"T2TahoeFixup-{cur_ver}-Release.zip", "T2TahoeFixup.kext", True),
        (f"T2WLANHashstore-{target_ver}-Release.zip", f"T2WLANHashstore-{cur_ver}-Release.zip", "T2WLANHashstore.kext", True),
        (f"T2WLANInjector-{target_ver}.zip", f"T2WLANInjector-{cur_ver}.zip", "T2WLANInjector.kext", False),
    )

    verified_shas: dict[str, str] = {}
    t2_dir = repo_root / "payloads" / "Kexts" / "T2"

    for new_name, old_name, bundle_name, require_macho in bundle_specs:
        asset = find_asset(target_rel, new_name)
        if not asset:
            raise RuntimeError(f"T2TahoeFixup {target_ver} missing expected asset {new_name}")
        if not args.dry_run:
            raw = download_bytes(asset["browser_download_url"])
            verified_shas[new_name] = verify_and_validate_kext_zip(
                new_name, raw, sums_map, bundle_name, require_macho, str(asset.get("digest") or "")
            )
            t2_dir.mkdir(parents=True, exist_ok=True)
            (t2_dir / new_name).write_bytes(raw)
            old_path = t2_dir / old_name
            if old_path.exists() and old_name != new_name:
                old_path.unlink()
        else:
            verified_shas[new_name] = sums_map.get(new_name, "")

    if not args.dry_run:
        for attr in ("t2tahoefixup_version", "t2wlan_injector_version", "t2wlan_hashstore_version"):
            constants_text = re.sub(
                rf"(self\.{attr}\s*(?::\s*str)?\s*=\s*['\"]){re.escape(cur_ver)}(['\"])",
                rf"\g<1>{target_ver}\g<2>",
                constants_text,
                count=1,
            )
        constants_path.write_text(constants_text, encoding="utf-8")

        for rel_path in VERSION_FILES:
            fp = repo_root / rel_path
            if not fp.exists():
                continue
            raw_text = fp.read_text(encoding="utf-8")
            next_text = replace_version_tokens(raw_text, cur_ver, target_ver)
            if next_text != raw_text:
                fp.write_text(next_text, encoding="utf-8")

    summary_lines = [
        "### T2TahoeFixup / T2WLAN Bundle Update",
        "",
        f"- Release: [{target_rel['tag_name']}]({target_rel['html_url']}) (`{cur_ver}` -> `{target_ver}`)",
        "",
        "Verified SHA-256 digests:",
        "```text",
    ]
    for fname, digest in sorted(verified_shas.items()):
        summary_lines.append(f"{digest}  {fname}")
    summary_lines.append("```")
    summary_md = "\n".join(summary_lines) + "\n"

    if args.summary_out:
        pathlib.Path(args.summary_out).write_text(summary_md, encoding="utf-8")

    print(
        json.dumps(
            {
                "dry_run": args.dry_run,
                "changed": True,
                "old_version": cur_ver,
                "new_version": target_ver,
                "tag": target_rel["tag_name"],
                "url": target_rel["html_url"],
                "sha256": verified_shas,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
