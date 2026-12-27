"""
t2_wifi_firmware.py: SSV-safe donor Wi-Fi firmware verification and staging for dropped T2 Macs.

Copies user-owned Apple Broadcom firmware from an existing local pre-Tahoe macOS volume
(or explicit donor folder) into /usr/local/share/firmware/wifi/<subdir>/ after verifying
every file's byte length and SHA-256 digest against a complete verified manifest revision
in t2_wifi_data.py.

Never modifies /System or /usr/share: APFS Signed System Volume (SSV) and SIP remain intact.
"""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ..datasets import t2_wifi_data
from . import subprocess_wrapper, utilities


LOCAL_WIFI_FIRMWARE_ROOT = Path("usr/local/share/firmware/wifi")
SYSTEM_WIFI_FIRMWARE_ROOT = Path("usr/share/firmware/wifi")
BROADCOM_VENDOR_ID = 0x14E4


@dataclass(frozen=True)
class FirmwareVerificationResult:
    ok: bool
    subdir: str
    directory: Path
    matched_files: int
    expected_files: int
    errors: tuple[str, ...]
    revision: str = ""


def get_model_wifi_spec(model: str) -> tuple[str, str, bool] | None:
    """
    Returns (chip_name, firmware_subdir, verified) for a dropped-Wi-Fi T2 model,
    or None if the model's Wi-Fi driver and firmware still ship natively in Tahoe.
    """
    if model in t2_wifi_data.T2_DROPPED_WIFI_VERIFIED_MODELS:
        chip, subdir = t2_wifi_data.T2_DROPPED_WIFI_VERIFIED_MODELS[model]
        return chip, subdir, True
    if model in t2_wifi_data.T2_DROPPED_WIFI_PENDING_MODELS:
        chip, subdir = t2_wifi_data.T2_DROPPED_WIFI_PENDING_MODELS[model]
        return chip, subdir, False
    return None


def get_verified_host_wifi_spec(computer) -> tuple[str, str, str] | None:
    """
    Returns (model, chip_name, firmware_subdir) only when the running Mac is a
    hardware-verified dropped-Wi-Fi T2 model with the matching Broadcom PCI card.
    Returns None on all other Macs.
    """
    if computer is None or not getattr(computer, "real_model", None):
        return None
    model = computer.real_model
    spec = get_model_wifi_spec(model)
    if spec is None or not spec[2]:
        return None
    chip, subdir, _ = spec
    hardware_ok, _ = check_host_hardware(model, computer)
    if not hardware_ok:
        return None
    return model, chip, subdir


def check_host_hardware(model: str, computer) -> tuple[bool, str]:
    """
    Confirm the running Mac is the hardware the dropped T2 Wi-Fi support is meant for:
    its real (unspoofed) model is model, it has a T2 chip, and its Wi-Fi card is the
    expected Broadcom chip. Returns (ok, message).

    Firmware staging writes as root, so it must never act for a different Mac than the
    one it runs on (for example via --model or a spoofed SMBIOS).
    """
    spec = get_model_wifi_spec(model)
    if spec is None:
        return False, f"{model} is not a T2 Mac with dropped Tahoe Wi-Fi support."
    chip, _, _ = spec

    if computer is None or not computer.real_model:
        return False, "Unable to detect this Mac's model."

    if computer.real_model != model:
        return False, f"This Mac is a {computer.real_model}, not a {model}; T2 Wi-Fi support for {model} only runs on a {model}."

    if not getattr(computer, "t2_chip", False) or not utilities.is_unsupported_t2_mac(computer.real_model):
        return False, f"No T2 chip detected on this {computer.real_model}."

    expected_device_id = t2_wifi_data.T2_DROPPED_WIFI_CHIP_DEVICE_IDS[chip]
    wifi = computer.wifi
    if wifi is None:
        return False, f"No Wi-Fi card detected; expected {chip} (pci{BROADCOM_VENDOR_ID:x},{expected_device_id:x})."
    if wifi.vendor_id != BROADCOM_VENDOR_ID or wifi.device_id != expected_device_id:
        found = f"pci{wifi.vendor_id:x},{wifi.device_id:x}"
        return False, f"Wi-Fi card {found} is not the expected {chip} (pci{BROADCOM_VENDOR_ID:x},{expected_device_id:x})."

    return True, f"Detected {model} with {chip} (pci{BROADCOM_VENDOR_ID:x},{expected_device_id:x})."


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def get_verified_manifests(subdir: str) -> list[tuple[str, dict[str, tuple[str, int]]]]:
    """
    Return all verified (revision_label, manifest) pairs for subdir.
    Each revision manifest is evaluated atomically; mixed-revision directories are rejected.
    """
    revisions: list[tuple[str, dict[str, tuple[str, int]]]] = []
    rev_map = getattr(t2_wifi_data, "T2_WIFI_VERIFIED_MANIFEST_REVISIONS", {}).get(subdir)
    if isinstance(rev_map, dict):
        for rev_name, manifest in rev_map.items():
            if manifest:
                revisions.append((rev_name, manifest))
    legacy = t2_wifi_data.T2_WIFI_VERIFIED_MANIFESTS.get(subdir)
    if legacy and not any(existing == legacy for _, existing in revisions):
        revisions.append(("default", legacy))
    return revisions


def _resolve_manifest_by_revision(subdir: str, revision: str) -> dict[str, tuple[str, int]]:
    for rev_name, manifest in get_verified_manifests(subdir):
        if rev_name == revision:
            return manifest
    raise ValueError(f"Unknown verified manifest revision {revision!r} for {subdir}")


def _verify_against_manifest(
    subdir: str,
    firmware_dir: Path,
    resolved_root: Path,
    revision: str,
    manifest: dict[str, tuple[str, int]],
    file_cache: dict[str, tuple[str | None, int, str]],
) -> FirmwareVerificationResult:
    matched = 0
    errors: list[str] = []

    for filename, (expected_sha, expected_size) in sorted(manifest.items()):
        cached = file_cache.get(filename)
        if cached is None:
            candidate = firmware_dir / filename
            if not candidate.exists():
                cached = (f"Missing {filename}", 0, "")
            else:
                try:
                    resolved_file = candidate.resolve(strict=True)
                except OSError as exc:
                    cached = (f"Unreadable {filename}: {exc}", 0, "")
                else:
                    if not _is_within(resolved_file, resolved_root):
                        cached = (f"Symlink escapes {subdir}: {filename}", 0, "")
                    elif not resolved_file.is_file():
                        cached = (f"Not a regular file: {filename}", 0, "")
                    else:
                        try:
                            data = resolved_file.read_bytes()
                        except OSError as exc:
                            cached = (f"Read failed for {filename}: {exc}", 0, "")
                        else:
                            cached = (None, len(data), _sha256_bytes(data))
            file_cache[filename] = cached

        read_err, actual_size, digest = cached
        if read_err is not None:
            errors.append(read_err)
            continue
        if actual_size != expected_size:
            errors.append(f"Size mismatch for {filename}: got {actual_size}, expected {expected_size}")
            continue
        if digest != expected_sha:
            errors.append(f"SHA-256 mismatch for {filename}: got {digest[:16]}..., expected {expected_sha[:16]}...")
            continue
        matched += 1

    ok = not errors and matched == len(manifest)
    return FirmwareVerificationResult(
        ok=ok,
        subdir=subdir,
        directory=firmware_dir,
        matched_files=matched,
        expected_files=len(manifest),
        errors=tuple(errors),
        revision=revision if ok else "",
    )


def verify_firmware_dir(subdir: str, firmware_dir: Path) -> FirmwareVerificationResult:
    """
    Cryptographically verify that firmware_dir contains every file listed in one
    complete verified SHA-256 manifest revision for subdir, rejecting escaping
    symlinks, mixed revisions, and mismatches.
    """
    revisions = get_verified_manifests(subdir)
    if not revisions:
        return FirmwareVerificationResult(
            ok=False,
            subdir=subdir,
            directory=firmware_dir,
            matched_files=0,
            expected_files=0,
            errors=(f"No verified SHA-256 manifest available for {subdir}",),
        )

    primary_len = len(revisions[0][1])
    if not firmware_dir.is_dir():
        return FirmwareVerificationResult(
            ok=False,
            subdir=subdir,
            directory=firmware_dir,
            matched_files=0,
            expected_files=primary_len,
            errors=(f"Directory does not exist: {firmware_dir}",),
        )

    try:
        resolved_root = firmware_dir.resolve(strict=True)
    except OSError as exc:
        return FirmwareVerificationResult(
            ok=False,
            subdir=subdir,
            directory=firmware_dir,
            matched_files=0,
            expected_files=primary_len,
            errors=(f"Cannot resolve {firmware_dir}: {exc}",),
        )

    file_cache: dict[str, tuple[str | None, int, str]] = {}
    best_failure: FirmwareVerificationResult | None = None
    for rev_name, manifest in revisions:
        result = _verify_against_manifest(subdir, firmware_dir, resolved_root, rev_name, manifest, file_cache)
        if result.ok:
            return result
        if best_failure is None or result.matched_files > best_failure.matched_files:
            best_failure = result

    assert best_failure is not None
    return best_failure


def _expand_source_candidates(source: Path, subdir: str) -> list[Path]:
    candidates: list[Path] = []
    for rel in (
        Path(),
        Path(subdir),
        SYSTEM_WIFI_FIRMWARE_ROOT / subdir,
        LOCAL_WIFI_FIRMWARE_ROOT / subdir,
        Path("System/Volumes/Data") / LOCAL_WIFI_FIRMWARE_ROOT / subdir,
    ):
        cand = source / rel if rel != Path() else source
        if cand not in candidates:
            candidates.append(cand)
    return candidates


def discover_donor_candidates(subdir: str, explicit_source: Path | None = None, volumes_root: Path = Path("/Volumes")) -> list[Path]:
    """
    Enumerate candidate local firmware directories for subdir.
    If explicit_source is given, only search within explicit_source.
    Otherwise check the booted system volume first, then mounted volumes under /Volumes.
    """
    if explicit_source is not None:
        return [p for p in _expand_source_candidates(explicit_source, subdir) if p.is_dir()]

    candidates: list[Path] = []
    seen: set[Path] = set()

    def _add(path: Path) -> None:
        if not path.is_dir():
            return
        try:
            resolved = path.resolve(strict=True)
        except OSError:
            return
        if resolved not in seen:
            seen.add(resolved)
            candidates.append(path)

    _add(Path("/") / SYSTEM_WIFI_FIRMWARE_ROOT / subdir)
    _add(Path("/") / LOCAL_WIFI_FIRMWARE_ROOT / subdir)

    if volumes_root.is_dir():
        try:
            entries = sorted(volumes_root.iterdir(), key=lambda p: p.name)
        except OSError:
            entries = []
        for volume in entries:
            if not volume.is_dir():
                continue
            _add(volume / SYSTEM_WIFI_FIRMWARE_ROOT / subdir)
            _add(volume / LOCAL_WIFI_FIRMWARE_ROOT / subdir)

    return candidates


def find_verified_donor_dir(
    model: str,
    explicit_source: Path | None = None,
    volumes_root: Path = Path("/Volumes"),
) -> tuple[Path | None, list[FirmwareVerificationResult]]:
    """
    Locate the first local donor firmware directory whose contents match a
    complete verified SHA-256 manifest revision for model.
    """
    spec = get_model_wifi_spec(model)
    if spec is None:
        return None, []
    _, subdir, verified = spec
    if not verified:
        return None, []

    checked: list[FirmwareVerificationResult] = []
    for candidate in discover_donor_candidates(subdir, explicit_source=explicit_source, volumes_root=volumes_root):
        result = verify_firmware_dir(subdir, candidate)
        checked.append(result)
        if result.ok:
            return candidate, checked
    return None, checked


def resolve_target_root(target_root: Path) -> Path:
    """
    Resolve a target macOS volume root so writes land on the writable Data volume
    rather than an unmounted/read-only sealed root volume when targeting an external
    Tahoe installation (e.g. /Volumes/Tahoe -> /Volumes/Tahoe - Data if present).
    """
    resolved = target_root.resolve()
    if resolved == Path("/"):
        return resolved

    # Never target inside /System or /usr directly as a volume root.
    if _is_within(resolved, Path("/System")) or _is_within(resolved, Path("/usr")):
        raise ValueError(f"Refusing to stage firmware into system path: {resolved}")

    data_sibling = resolved.parent / f"{resolved.name} - Data"
    is_system_vol = (resolved / "System/Library/CoreServices/SystemVersion.plist").is_file()
    if is_system_vol:
        if data_sibling.is_dir():
            logging.info(f"- Target {resolved} is a sealed System volume; targeting Data volume {data_sibling}")
            return data_sibling.resolve()
        if not os.access(resolved, os.W_OK):
            raise ValueError(
                f"{resolved} is a read-only macOS System volume and its Data volume "
                f"({data_sibling.name}) is not mounted. Mount or select the Data volume directly."
            )
    return resolved


def staged_firmware_dir(model: str, target_root: Path = Path("/")) -> Path | None:
    """Return the expected /usr/local/share/firmware/wifi/<subdir> path for a verified model."""
    spec = get_model_wifi_spec(model)
    if spec is None or not spec[2]:
        return None
    _, subdir, _ = spec
    resolved_target = resolve_target_root(target_root)
    return resolved_target / LOCAL_WIFI_FIRMWARE_ROOT / subdir


def is_firmware_staged(model: str, target_root: Path = Path("/")) -> bool:
    """Return True if verified SSV-safe Wi-Fi firmware is already staged for model."""
    spec = get_model_wifi_spec(model)
    if spec is None or not spec[2]:
        return False
    dest = staged_firmware_dir(model, target_root=target_root)
    if dest is None or not dest.is_dir():
        return False
    return verify_firmware_dir(spec[1], dest).ok


def _validate_dest_parent(target_root: Path, dest_dir: Path) -> None:
    """Ensure every existing path component between target_root and dest_dir is non-symlink and inside allowed roots."""
    resolved_root = target_root.resolve()
    allowed_roots = [resolved_root]
    if resolved_root == Path("/"):
        allowed_roots.append(Path("/System/Volumes/Data/usr/local"))

    current = resolved_root
    for part in dest_dir.relative_to(resolved_root).parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(f"Refusing to follow symlink in destination path: {current}")
        if current.exists():
            resolved_current = current.resolve()
            if not any(_is_within(resolved_current, root) for root in allowed_roots):
                raise ValueError(f"Destination escapes target root: {current}")


def _write_verified_staging_tree(
    subdir: str,
    donor_dir: Path,
    staging_dir: Path,
    manifest: dict[str, tuple[str, int]] | None = None,
) -> int:
    """
    Copy verified manifest files from donor_dir into staging_dir as regular files
    (resolving internal symlinks within donor_dir so /usr/local/share/firmware/wifi
    contains self-contained files with mode 0644) and re-verify every byte written.
    """
    if manifest is None:
        donor_result = verify_firmware_dir(subdir, donor_dir)
        if not donor_result.ok:
            raise ValueError(f"Donor verification failed: {'; '.join(donor_result.errors[:5])}")
        manifest = _resolve_manifest_by_revision(subdir, donor_result.revision)

    resolved_donor = donor_dir.resolve(strict=True)
    staging_dir.mkdir(mode=0o755, parents=True, exist_ok=True)

    count = 0
    for filename, (expected_sha, expected_size) in sorted(manifest.items()):
        src = (donor_dir / filename).resolve(strict=True)
        if not _is_within(src, resolved_donor) or not src.is_file():
            raise ValueError(f"Donor symlink escapes {subdir}: {filename}")
        data = src.read_bytes()
        if len(data) != expected_size or _sha256_bytes(data) != expected_sha:
            raise ValueError(f"Donor file failed verification during staging: {filename}")
        out_file = staging_dir / filename
        out_file.write_bytes(data)
        os.chmod(out_file, 0o644)
        count += 1

    post = verify_firmware_dir(subdir, staging_dir)
    if not post.ok:
        raise ValueError(f"Staging tree verification failed: {'; '.join(post.errors[:5])}")
    return count


def stage_firmware(
    model: str,
    computer,
    explicit_source: Path | None = None,
    target_root: Path = Path("/"),
    use_root: bool = True,
) -> tuple[bool, str]:
    """
    Stage cryptographically verified donor Wi-Fi firmware for model into
    <target_root>/usr/local/share/firmware/wifi/<subdir>/.

    Only runs when computer (the running Mac) is model with the expected Wi-Fi chip;
    see check_host_hardware().
    """
    spec = get_model_wifi_spec(model)
    if spec is None:
        return False, f"{model} uses stock macOS Tahoe Wi-Fi firmware and does not need local firmware staging."

    chip, subdir, verified = spec
    if not verified:
        return (
            False,
            f"{model} ({chip}) does not yet have hardware-tested support or verified SHA-256 digests "
            f"in T2WLANHashstore.kext v1.2.0.",
        )

    hardware_ok, hardware_message = check_host_hardware(model, computer)
    if not hardware_ok:
        return False, f"Refusing to stage {chip} firmware: {hardware_message}"

    try:
        resolved_target = resolve_target_root(target_root)
        dest_root = resolved_target / LOCAL_WIFI_FIRMWARE_ROOT
        dest_dir = dest_root / subdir
        _validate_dest_parent(resolved_target, dest_dir)
    except (ValueError, OSError) as exc:
        return False, f"Invalid staging target {target_root}: {exc}"

    if explicit_source is None and dest_dir.is_dir():
        existing = verify_firmware_dir(subdir, dest_dir)
        if existing.ok:
            rev_suffix = f" ({existing.revision})" if existing.revision and existing.revision != "default" else ""
            return True, f"Verified {chip} firmware ({existing.matched_files} files{rev_suffix}) is already staged at {dest_dir}."

    donor_dir, checked = find_verified_donor_dir(model, explicit_source=explicit_source)
    if donor_dir is None:
        if explicit_source is not None:
            detail = checked[0].errors[0] if checked and checked[0].errors else "no matching firmware files found"
            return False, f"No verified {subdir} firmware found under {explicit_source} ({detail})."
        return (
            False,
            f"No verified local {subdir} donor firmware found in /usr/share/firmware/wifi/ or /Volumes/*/usr/share/firmware/wifi/. "
            f"Run this from macOS 12-15 before upgrading, or pass --t2_wifi_source <path-to-pre-Tahoe-volume-or-folder>.",
        )

    if donor_dir.resolve(strict=True) == (dest_dir.resolve() if dest_dir.exists() else dest_dir):
        return True, f"Verified {chip} firmware is already staged at {dest_dir}."

    donor_result = checked[-1] if checked and checked[-1].ok else verify_firmware_dir(subdir, donor_dir)
    if not donor_result.ok:
        detail = donor_result.errors[0] if donor_result.errors else "verification failed"
        return False, f"Verification failed for donor {donor_dir}: {detail}"

    try:
        matched_manifest = _resolve_manifest_by_revision(subdir, donor_result.revision)
        with tempfile.TemporaryDirectory(prefix="oclp-t2-wifi-") as tmp_str:
            staging_dir = Path(tmp_str) / subdir
            count = _write_verified_staging_tree(subdir, donor_dir, staging_dir, manifest=matched_manifest)

            need_privilege = use_root and os.geteuid() != 0
            if not need_privilege:
                dest_root.mkdir(mode=0o755, parents=True, exist_ok=True)
                if dest_dir.exists() or dest_dir.is_symlink():
                    if dest_dir.is_symlink() or dest_dir.is_file():
                        dest_dir.unlink()
                    else:
                        shutil.rmtree(dest_dir)
                shutil.copytree(staging_dir, dest_dir, symlinks=False)
                for item in dest_dir.iterdir():
                    if item.is_file():
                        os.chmod(item, 0o644)
            else:
                manifest_files = [str(dest_dir / filename) for filename in sorted(matched_manifest)]
                commands: list[list[str]] = []
                if not dest_root.is_dir():
                    commands.append(["/bin/mkdir", "-p", str(dest_root)])
                    commands.append(["/bin/chmod", "0755", str(dest_root)])
                if dest_dir.exists() or dest_dir.is_symlink():
                    commands.append(["/bin/rm", "-rf", str(dest_dir)])
                commands.extend([
                    ["/bin/cp", "-R", str(staging_dir), str(dest_dir)],
                    ["/usr/sbin/chown", "-R", "root:wheel", str(dest_dir)],
                    ["/bin/chmod", "0755", str(dest_dir)],
                    ["/bin/chmod", "0644", *manifest_files],
                ])
                for cmd in commands:
                    res = subprocess_wrapper.run_as_root(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                    if res.returncode != 0:
                        subprocess_wrapper.log(res)
                        raw_out = res.stdout
                        if isinstance(raw_out, bytes):
                            raw_out = raw_out.decode(errors="replace")
                        if raw_out and "User canceled" in raw_out:
                            return False, "Administrator authorization was canceled; firmware was not staged."
                        return False, f"Failed while staging {subdir} into {dest_dir} (command: {cmd[0]})."
    except (ValueError, OSError) as exc:
        return False, f"Failed while staging {subdir} into {dest_dir}: {exc}"

    post_dest = verify_firmware_dir(subdir, dest_dir)
    if not post_dest.ok:
        return False, f"Post-stage verification failed for {dest_dir}: {'; '.join(post_dest.errors[:5])}"

    rev_suffix = f" ({post_dest.revision})" if post_dest.revision and post_dest.revision != "default" else ""
    logging.info(f"Staged and verified {count} {chip} firmware files{rev_suffix} to {dest_dir}")
    return True, f"Staged and verified {count} {chip} firmware files{rev_suffix} from {donor_dir} to {dest_dir} (SSV untouched)."
