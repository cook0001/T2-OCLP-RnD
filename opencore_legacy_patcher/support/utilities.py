"""
utilities.py: Utility functions for OpenCore Legacy Patcher
"""

import os
import re
import sys
import math
import time
import fcntl
import atexit
import codecs
import shutil
import logging
import argparse
import binascii
import plistlib
import threading
import subprocess
try:
    import py_sip_xnu
except ImportError:
    py_sip_xnu = None

from pathlib import Path
from typing import Callable, Optional, Union

from ..detections import ioreg

from ..datasets import model_array


def is_t2_mac(model: str, constants_obj=None) -> bool:
    """Return True if model (or the live host when building locally) has an Apple T2 chip."""
    if model in model_array.T2Macs:
        return True
    if constants_obj is not None and not getattr(constants_obj, "custom_model", None):
        computer = getattr(constants_obj, "computer", None)
        if computer is not None and getattr(computer, "t2_chip", False):
            return True
    return False


def is_unsupported_t2_mac(model: str) -> bool:
    """Return True if model is an Apple T2 Mac dropped from macOS 26 Tahoe."""
    return model in model_array.T2TahoeDroppedMacs


def t2_only_unsupported_message(model: str) -> str:
    """Return a consistent error message when a non-supported model is targeted."""
    supported = ", ".join(model_array.T2TahoeDroppedMacs)
    if model in model_array.T2NativeTahoeMacs:
        return (
            f"Model '{model}' natively supports macOS Tahoe and does not require OpenCore Legacy Patcher T2. "
            f"Supported targets are the 10 Tahoe-dropped Apple T2 Macs ({supported})."
        )
    return (
        f"Model '{model}' is not a supported Tahoe-dropped Apple T2 Mac. "
        f"OpenCore Legacy Patcher T2 only supports Tahoe-dropped Apple T2 Intel Macs ({supported}). "
        "For non-T2 Macs, use https://github.com/cook0001/OpenCore-Legacy-Patcher."
    )


def hexswap(input_hex: str):
    hex_pairs = [input_hex[i : i + 2] for i in range(0, len(input_hex), 2)]
    hex_rev = hex_pairs[::-1]
    hex_str = "".join(["".join(x) for x in hex_rev])
    return hex_str.upper()


def string_to_hex(input_string):
    if not (len(input_string) % 2) == 0:
        input_string = "0" + input_string
    input_string = hexswap(input_string)
    input_string = binascii.unhexlify(input_string)
    return input_string


def human_fmt(num):
    for unit in ["B", "KB", "MB", "GB", "TB", "PB"]:
        if abs(num) < 1000.0:
            return "%3.1f %s" % (num, unit)
        num /= 1000.0
    return "%.1f %s" % (num, "EB")


def seconds_to_readable_time(seconds) -> str:
    """
    Convert seconds to a concise human-readable duration (e.g. '42s', '4m 12s', '1h 04m').
    """
    try:
        secs_float = float(seconds)
    except (TypeError, ValueError):
        return "Calculating..."

    if math.isnan(secs_float) or math.isinf(secs_float) or secs_float < 0:
        return "Calculating..."

    total_seconds = int(round(secs_float))
    if total_seconds == 0:
        return "< 1s"
    if total_seconds < 60:
        return f"{total_seconds}s"

    years, rem = divmod(total_seconds, 31536000)
    days, rem = divmod(rem, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)

    if years > 0:
        return "Over a year"
    if days > 31:
        return "Over a month"
    if days > 0:
        return f"{days}d {hours}h" if hours > 0 else f"{days}d"
    if hours > 0:
        return f"{hours}h {minutes:02d}m"
    return f"{minutes}m {secs:02d}s"


class ProgressTracker:
    """
    Tracks monotonic progress, EWMA-smoothed throughput, stall detection, and ETA.
    """

    def __init__(self, total: float = 0.0, alpha: float = 0.25, stall_threshold: float = 6.0) -> None:
        now = time.monotonic()
        self.total: float = max(0.0, float(total))
        self.completed: float = 0.0
        self.alpha: float = alpha
        self.stall_threshold: float = stall_threshold
        self.start_time: float = now
        self._last_sample_time: float = now
        self._last_sample_value: float = 0.0
        self._last_advance_time: float = now
        self._ema_rate: Optional[float] = None

    def reset(self, total: float = 0.0, now: Optional[float] = None) -> None:
        ts = time.monotonic() if now is None else now
        self.total = max(0.0, float(total))
        self.completed = 0.0
        self.start_time = ts
        self._last_sample_time = ts
        self._last_sample_value = 0.0
        self._last_advance_time = ts
        self._ema_rate = None

    def update(self, completed: float, total: Optional[float] = None, now: Optional[float] = None) -> None:
        ts = time.monotonic() if now is None else now
        if total is not None and total >= 0:
            self.total = float(total)
        val = max(0.0, float(completed))
        if self.total > 0:
            val = min(val, self.total)
        if val > self.completed:
            self._last_advance_time = ts
            self.completed = val

        dt = ts - self._last_sample_time
        if dt >= 0.5:
            dv = self.completed - self._last_sample_value
            inst_rate = max(0.0, dv / dt)
            if dv > 0:
                if self._ema_rate is None:
                    self._ema_rate = inst_rate
                else:
                    self._ema_rate = self.alpha * inst_rate + (1.0 - self.alpha) * self._ema_rate
            elif self._ema_rate is not None and (ts - self._last_advance_time) >= self.stall_threshold:
                # Decay smoothly toward cumulative average during long USB flush pauses
                elapsed = max(ts - self.start_time, 1e-6)
                avg_rate = self.completed / elapsed
                self._ema_rate = 0.5 * self._ema_rate + 0.5 * avg_rate
            self._last_sample_time = ts
            self._last_sample_value = self.completed

    def percent(self) -> float:
        if self.total <= 0:
            return -1.0
        return max(0.0, min((self.completed / self.total) * 100.0, 100.0))

    def speed(self, now: Optional[float] = None) -> float:
        ts = time.monotonic() if now is None else now
        elapsed = max(ts - self.start_time, 1e-6)
        avg_rate = self.completed / elapsed
        if self._ema_rate is not None and self._ema_rate > 0:
            return 0.65 * self._ema_rate + 0.35 * avg_rate
        return avg_rate

    def is_stalled(self, now: Optional[float] = None) -> bool:
        ts = time.monotonic() if now is None else now
        if self.completed <= 0:
            return False
        if self.total > 0 and self.completed >= self.total:
            return False
        return (ts - self._last_advance_time) >= self.stall_threshold

    def eta_seconds(self, now: Optional[float] = None) -> float:
        if self.total <= 0 or self.completed <= 0:
            return -1.0
        remaining = max(0.0, self.total - self.completed)
        if remaining == 0.0:
            return 0.0
        rate = self.speed(now=now)
        if rate <= 0:
            return -1.0
        return remaining / rate

    def eta_text(self, now: Optional[float] = None) -> str:
        eta = self.eta_seconds(now=now)
        return seconds_to_readable_time(eta)


_F_NOCACHE = getattr(fcntl, "F_NOCACHE", 48)


def _set_nocache(fd: int) -> None:
    if sys.platform != "darwin":
        return
    try:
        fcntl.fcntl(fd, _F_NOCACHE, 1)
    except OSError:
        pass


def copy_file_with_progress(
    src: Union[str, Path],
    dst: Union[str, Path],
    *,
    chunk_size: int = 4 * 1024 * 1024,
    unbuffered: bool = True,
    on_progress: Optional[Callable[[int, int], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> bool:
    """
    Copy a single file with byte-level progress callbacks, optional macOS F_NOCACHE
    direct-to-media writes (reduces USB 2.0 burst/pause stalls), and cancellation.
    """
    src_path = Path(src)
    dst_path = Path(dst)
    total_size = src_path.stat().st_size
    dst_path.parent.mkdir(parents=True, exist_ok=True)

    copied = 0
    if on_progress is not None:
        on_progress(0, total_size)

    try:
        with src_path.open("rb") as f_in, dst_path.open("wb") as f_out:
            if unbuffered:
                _set_nocache(f_in.fileno())
                _set_nocache(f_out.fileno())
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    try:
                        f_out.close()
                    finally:
                        dst_path.unlink(missing_ok=True)
                    return False
                chunk = f_in.read(chunk_size)
                if not chunk:
                    break
                f_out.write(chunk)
                copied += len(chunk)
                if on_progress is not None:
                    on_progress(copied, total_size)
            f_out.flush()
            try:
                os.fsync(f_out.fileno())
            except OSError:
                pass
        shutil.copymode(src_path, dst_path)
    except Exception:
        dst_path.unlink(missing_ok=True)
        raise

    if on_progress is not None:
        on_progress(total_size, total_size)
    return True


def copy_directory_with_progress(
    src_dir: Union[str, Path],
    dst_dir: Union[str, Path],
    *,
    chunk_size: int = 4 * 1024 * 1024,
    unbuffered: bool = True,
    on_progress: Optional[Callable[[int, int], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> bool:
    """
    Recursively copy a directory tree with cumulative byte progress and cancellation.
    """
    src_root = Path(src_dir)
    dst_root = Path(dst_dir)
    file_entries: list[tuple[Path, Path, int]] = []
    symlink_entries: list[tuple[Path, Path]] = []
    dir_entries: list[Path] = [dst_root]
    total_bytes = 0

    for root, dirs, files in os.walk(src_root, followlinks=False):
        rel_root = Path(root).relative_to(src_root)
        for d in dirs:
            src_d = Path(root) / d
            dst_d = dst_root / rel_root / d
            if src_d.is_symlink():
                symlink_entries.append((src_d, dst_d))
            else:
                dir_entries.append(dst_d)
        for f in files:
            src_f = Path(root) / f
            dst_f = dst_root / rel_root / f
            if src_f.is_symlink():
                symlink_entries.append((src_f, dst_f))
            else:
                try:
                    size = src_f.lstat().st_size
                except OSError:
                    size = 0
                total_bytes += size
                file_entries.append((src_f, dst_f, size))

    for d in dir_entries:
        d.mkdir(parents=True, exist_ok=True)
    for src_link, dst_link in symlink_entries:
        dst_link.parent.mkdir(parents=True, exist_ok=True)
        if dst_link.exists() or dst_link.is_symlink():
            dst_link.unlink()
        os.symlink(os.readlink(src_link), dst_link)

    copied_so_far = 0
    if on_progress is not None:
        on_progress(0, total_bytes)

    for src_f, dst_f, size in file_entries:
        if cancel_event is not None and cancel_event.is_set():
            return False

        def _file_cb(file_done: int, _file_total: int, base: int = copied_so_far) -> None:
            if on_progress is not None:
                on_progress(base + file_done, total_bytes)

        ok = copy_file_with_progress(
            src_f,
            dst_f,
            chunk_size=chunk_size,
            unbuffered=unbuffered,
            on_progress=_file_cb,
            cancel_event=cancel_event,
        )
        if not ok:
            return False
        copied_so_far += size

    if on_progress is not None:
        on_progress(total_bytes, total_bytes)
    return True


def hdiutil_verify_with_progress(
    dmg_path: Union[str, Path],
    *,
    on_progress: Optional[Callable[[float], None]] = None,
    on_message: Optional[Callable[[str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> tuple[int, str, bool]:
    """
    Run `hdiutil verify -puppetstrings` while streaming PERCENT and MESSAGE updates.
    Returns (returncode, combined_output, was_cancelled).
    """
    proc = subprocess.Popen(
        ["/usr/bin/hdiutil", "verify", "-puppetstrings", str(dmg_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    cancelled = False
    output_lines: list[str] = []

    def _cancel_watcher() -> None:
        nonlocal cancelled
        if cancel_event is None:
            return
        while proc.poll() is None:
            if cancel_event.wait(0.1):
                if proc.poll() is None:
                    cancelled = True
                    try:
                        proc.terminate()
                    except OSError:
                        pass
                return

    watcher = threading.Thread(target=_cancel_watcher, daemon=True)
    watcher.start()

    decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
    pending = ""

    def _handle_line(raw_line: str) -> None:
        line = raw_line.strip()
        if not line:
            return
        output_lines.append(line)
        if line.startswith("PERCENT:"):
            try:
                pct = float(line.split(":", 1)[1].strip())
                if pct >= 0.0 and on_progress is not None:
                    on_progress(min(pct, 100.0))
            except ValueError:
                pass
        elif line.startswith("MESSAGE:"):
            msg = line.split(":", 1)[1].strip()
            if msg and on_message is not None:
                on_message(msg)
        else:
            if on_message is not None:
                on_message(line)

    try:
        while True:
            raw = proc.stdout.read1(4096) if hasattr(proc.stdout, "read1") else proc.stdout.read(4096)
            if not raw:
                break
            chunk = decoder.decode(raw, final=False)
            if not chunk:
                continue
            pending += chunk
            parts = pending.replace("\r", "\n").split("\n")
            pending = parts.pop()
            for part in parts:
                _handle_line(part)
        tail = decoder.decode(b"", final=True)
        if tail:
            pending += tail
        for part in pending.replace("\r", "\n").split("\n"):
            _handle_line(part)
    finally:
        try:
            proc.stdout.close()
        except Exception:
            pass
        returncode = proc.wait()
        watcher.join(timeout=1.0)

    return returncode, "\n".join(output_lines), cancelled


def parse_installer_progress_line(line: str) -> tuple[Optional[float], Optional[str]]:
    """
    Parse a line from `/usr/sbin/installer -verboseR`.
    Returns (percent_or_none, phase_or_status_or_none).
    """
    stripped = (line or "").strip()
    if stripped.startswith("installer:%"):
        try:
            pct = float(stripped.removeprefix("installer:%").strip())
            return max(0.0, min(pct, 100.0)), None
        except ValueError:
            return None, None
    if stripped.startswith("installer:PHASE:"):
        phase = stripped.removeprefix("installer:PHASE:").strip()
        return None, phase or None
    if stripped.startswith("installer:STATUS:"):
        status = stripped.removeprefix("installer:STATUS:").strip()
        return None, status or None
    return None, None


_PCT_RE = re.compile(r"(\d+(?:\.\d+)?)%")


def parse_createinstallmedia_line(line: str) -> tuple[Optional[float], Optional[str]]:
    """
    Parse live progress lines from Apple's `createinstallmedia`.
    Returns (copy_percent_or_none, human_phase_or_none).
    """
    stripped = (line or "").strip()
    if not stripped:
        return None, None
    low = stripped.lower()
    if low.startswith("erasing disk"):
        return None, "Erasing USB drive..."
    if low.startswith("copying to disk"):
        matches = _PCT_RE.findall(stripped)
        pct = float(matches[-1]) if matches else None
        return (min(pct, 100.0) if pct is not None else None), "Copying macOS installer to USB drive..."
    if "making disk bootable" in low:
        return None, "Making USB drive bootable..."
    if "copying boot files" in low:
        return None, "Copying boot files..."
    if "install media now available at" in low:
        return 100.0, stripped
    return None, None


def suppress_volume_spotlight(mount_point: Union[str, Path]) -> None:
    """
    Best-effort disable Spotlight indexing on a freshly created USB installer
    volume so mds/mdworker does not contend with slow USB 2.0 I/O.
    """
    if not mount_point:
        return
    root = Path(mount_point)
    if not root.is_dir():
        return
    try:
        (root / ".metadata_never_index").touch(exist_ok=True)
    except OSError:
        pass
    try:
        subprocess.run(
            ["/usr/bin/mdutil", "-i", "off", str(root)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def header(lines):
    lines = [i for i in lines if i is not None]
    total_length = len(max(lines, key=len)) + 4
    logging.info("#" * (total_length))
    for line in lines:
        left_side = math.floor(((total_length - 2 - len(line.strip())) / 2))
        logging.info("#" + " " * left_side + line.strip() + " " * (total_length - len("#" + " " * left_side + line.strip()) - 1) + "#")
    logging.info("#" * total_length)


RECOVERY_STATUS = None


def check_recovery():
    global RECOVERY_STATUS  # pylint: disable=global-statement # We need to cache the result

    if RECOVERY_STATUS is None:
        RECOVERY_STATUS = Path("/System/Library/BaseSystem").exists()

    return RECOVERY_STATUS


def get_disk_path():
    root_partition_info = plistlib.loads(subprocess.run(["/usr/sbin/diskutil", "info", "-plist", "/"], stdout=subprocess.PIPE).stdout.decode().strip().encode())
    root_mount_path = root_partition_info["DeviceIdentifier"]
    root_mount_path = root_mount_path[:-2] if root_mount_path.count("s") > 1 else root_mount_path
    return root_mount_path


def check_if_root_is_apfs_snapshot():
    root_partition_info = plistlib.loads(subprocess.run(["/usr/sbin/diskutil", "info", "-plist", "/"], stdout=subprocess.PIPE).stdout.decode().strip().encode())
    try:
        is_snapshotted = root_partition_info["APFSSnapshot"]
    except KeyError:
        is_snapshotted = False
    return is_snapshotted


def check_seal() -> bool:
    """Return True when the booted APFS root snapshot reports Snapshot Sealed: Yes."""
    try:
        sealed = subprocess.run(["/usr/sbin/diskutil", "apfs", "list"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except (OSError, subprocess.SubprocessError):
        return False
    if sealed.returncode != 0:
        return False
    return "Snapshot Sealed:           Yes" in sealed.stdout.decode(errors="replace")


def get_sip_status() -> Optional[int]:
    """Return the active macOS SIP CSR bitmask (0x0 = fully enabled), or None if unavailable."""
    if py_sip_xnu is None:
        return None
    try:
        return int(py_sip_xnu.SipXnu().get_sip_status().value)
    except Exception:
        return None


def check_filesystem_type():
    # Expected to return 'apfs' or 'hfs'
    filesystem_type = plistlib.loads(subprocess.run(["/usr/sbin/diskutil", "info", "-plist", "/"], stdout=subprocess.PIPE).stdout.decode().strip().encode())
    return filesystem_type["FilesystemType"]


def friendly_hex(integer: int):
    return "{:02X}".format(integer)

sleep_process = None
_sleep_lock = threading.Lock()
_sleep_refcount = 0
_sleep_atexit_registered = False


def _force_enable_sleep_on_exit() -> None:
    enable_sleep_after_running(force=True)


def disable_sleep_while_running():
    global sleep_process, _sleep_refcount, _sleep_atexit_registered
    with _sleep_lock:
        _sleep_refcount += 1
        if sleep_process is None:
            logging.info("Disabling Idle Sleep")
            sleep_process = subprocess.Popen(["/usr/bin/caffeinate", "-d", "-i", "-s"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if not _sleep_atexit_registered:
            atexit.register(_force_enable_sleep_on_exit)
            _sleep_atexit_registered = True


def enable_sleep_after_running(force: bool = False):
    global sleep_process, _sleep_refcount
    with _sleep_lock:
        if force:
            _sleep_refcount = 0
        elif _sleep_refcount > 0:
            _sleep_refcount -= 1
        if _sleep_refcount == 0 and sleep_process is not None:
            logging.info("Re-enabling Idle Sleep")
            try:
                sleep_process.kill()
                sleep_process.wait(timeout=2.0)
            except Exception:
                pass
            sleep_process = None


def check_kext_loaded(bundle_id: str) -> str:
    """
    Checks if a kext is loaded

    Parameters:
        bundle_id (str): The bundle ID of the kext to check

    Returns:
        str: The version of the kext if it is loaded, or "" if it is not loaded
    """
    # Name (Version) UUID <Linked Against>
    # no UUID for kextstat
    pattern = re.compile(re.escape(bundle_id) + r"\s+\((?P<version>.+)\)")

    args = ["/usr/sbin/kextstat", "-list-only", "-bundle-id", bundle_id]

    if Path("/usr/bin/kmutil").exists():
        args = ["/usr/bin/kmutil", "showloaded", "--list-only", "--variant-suffix", "release", "--optional-identifier", bundle_id]

    try:
        kext_loaded = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except (OSError, subprocess.SubprocessError):
        return ""
    if kext_loaded.returncode != 0:
        return ""
    output = kext_loaded.stdout.decode()
    if not output.strip():
        return ""
    match = pattern.search(output)
    if match:
        return match.group("version")
    return ""


def check_oclp_boot():
    return bool(get_nvram("OCLP-Version", "4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102", decode=True))


def check_secure_boot_model():
    sbm_byte = get_nvram("HardwareModel", "94B73556-2197-4702-82A8-3E1337DAFBFB", decode=False)
    if sbm_byte:
        sbm_byte = sbm_byte.replace(b"\x00", b"")
        sbm_string = sbm_byte.decode("utf-8")
        return sbm_string
    return None

def check_ap_security_policy():
    ap_security_policy_byte = get_nvram("AppleSecureBootPolicy", "94B73556-2197-4702-82A8-3E1337DAFBFB", decode=False)
    if ap_security_policy_byte:
        # Supported Apple Secure Boot Policy values:
        #     AppleImg4SbModeDisabled = 0,
        #     AppleImg4SbModeMedium   = 1,
        #     AppleImg4SbModeFull     = 2
        # Ref: https://github.com/acidanthera/OpenCorePkg/blob/f7c1a3d483fa2535b6a62c25a4f04017bfeee09a/Include/Apple/Protocol/AppleImg4Verification.h#L27-L31
        return int.from_bytes(ap_security_policy_byte, byteorder="little")
    return 0


clear = True


def disable_cls():
    global clear
    clear = False


def cls():
    global clear
    if not clear:
        return
    if check_cli_args() is None:
        # Our GUI does not support clear screen
        if not check_recovery():
            os.system("cls" if os.name == "nt" else "clear")
        else:
            logging.info("\u001Bc")

def check_command_line_tools():
    # Determine whether Command Line Tools exist
    xcode_select = subprocess.run(["/usr/bin/xcode-select", "--print-path"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if xcode_select.returncode == 0:
        return True
    else:
        return False

def get_nvram(variable: str, uuid: str = None, *, decode: bool = False):
    # TODO: Properly fix for El Capitan, which does not print the XML representation even though we say to

    if uuid is not None:
        uuid += ":"
    else:
        uuid = ""

    nvram = ioreg.IORegistryEntryFromPath(ioreg.kIOMasterPortDefault, "IODeviceTree:/options".encode())

    value = ioreg.IORegistryEntryCreateCFProperty(nvram, f"{uuid}{variable}", ioreg.kCFAllocatorDefault, ioreg.kNilOptions)

    ioreg.IOObjectRelease(nvram)

    if not value:
        return None

    value = ioreg.corefoundation_to_native(value)

    if decode:
        if isinstance(value, bytes):
            try:
                value = value.strip(b"\0").decode()
            except UnicodeDecodeError:
                # Some sceanrios the firmware will throw garbage in
                # ie. iMac12,2 with FireWire boot-path
                value = None
        elif isinstance(value, str):
            value = value.strip("\0")
    return value


def get_rom(variable: str, *, decode: bool = False):
    # TODO: Properly fix for El Capitan, which does not print the XML representation even though we say to

    rom = ioreg.IORegistryEntryFromPath(ioreg.kIOMasterPortDefault, "IODeviceTree:/rom".encode())

    value = ioreg.IORegistryEntryCreateCFProperty(rom, variable, ioreg.kCFAllocatorDefault, ioreg.kNilOptions)

    ioreg.IOObjectRelease(rom)

    if not value:
        return None

    value = ioreg.corefoundation_to_native(value)

    if decode and isinstance(value, bytes):
        value = value.strip(b"\0").decode()
    return value

def get_firmware_vendor(*, decode: bool = False):
    efi = ioreg.IORegistryEntryFromPath(ioreg.kIOMasterPortDefault, "IODeviceTree:/efi".encode())
    value = ioreg.IORegistryEntryCreateCFProperty(efi, "firmware-vendor", ioreg.kCFAllocatorDefault, ioreg.kNilOptions)
    ioreg.IOObjectRelease(efi)

    if not value:
        return None

    value = ioreg.corefoundation_to_native(value)
    if decode:
        if isinstance(value, bytes):
            value = value.strip(b"\0").decode()
        elif isinstance(value, str):
            value = value.strip("\0")
    return value


def find_apfs_physical_volume(device):
    # ex: disk3s1s1
    # return: [disk0s2]
    disk_list = None
    physical_disks = []
    try:
        disk_list = plistlib.loads(subprocess.run(["/usr/sbin/diskutil", "info", "-plist", device], stdout=subprocess.PIPE).stdout)
    except TypeError:
        pass

    if disk_list:
        try:
            # Note: Fusion Drive Macs return multiple APFSPhysicalStores:
            # APFSPhysicalStores:
            #  - 0:
            #      APFSPhysicalStore: disk0s2
            #  - 1:
            #      APFSPhysicalStore: disk3s2
            for disk in disk_list["APFSPhysicalStores"]:
                physical_disks.append(disk["APFSPhysicalStore"])
        except KeyError:
            pass
    return physical_disks


def detect_fusion_drive() -> bool:
    """
    Detect whether the host has an active APFS or CoreStorage Fusion Drive.
    """
    try:
        root_res = subprocess.run(
            ["/usr/sbin/diskutil", "info", "-plist", "/"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if root_res.returncode == 0 and root_res.stdout.strip():
            root_info = plistlib.loads(root_res.stdout)
            if isinstance(root_info, dict):
                if len(root_info.get("APFSPhysicalStores") or []) > 1:
                    return True
                if root_info.get("CoreStorageLogicalVolumeGroupFusionDrive") is True:
                    return True
    except (OSError, subprocess.SubprocessError, plistlib.InvalidFileException, TypeError, ValueError):
        pass

    try:
        apfs_res = subprocess.run(
            ["/usr/sbin/diskutil", "apfs", "list", "-plist"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if apfs_res.returncode == 0 and apfs_res.stdout.strip():
            apfs_info = plistlib.loads(apfs_res.stdout)
            if isinstance(apfs_info, dict):
                for container in apfs_info.get("Containers") or []:
                    if not isinstance(container, dict):
                        continue
                    if container.get("Fusion") is True:
                        return True
                    if len(container.get("PhysicalStores") or []) > 1:
                        return True
    except (OSError, subprocess.SubprocessError, plistlib.InvalidFileException, TypeError, ValueError):
        pass

    return False

def clean_device_path(device_path: str):
    # ex:
    #   'PciRoot(0x0)/Pci(0xA,0x0)/Sata(0x0,0x0,0x0)/HD(1,GPT,C0778F23-3765-4C8E-9BFA-D60C839E7D2D,0x28,0x64000)/EFI\OC\OpenCore.efi'
    #   'PciRoot(0x0)/Pci(0x1A,0x7)/USB(0x0,0x0)/USB(0x2,0x0)/HD(2,GPT,4E929909-2074-43BA-9773-61EBC110A670,0x64800,0x38E3000)/EFI\OC\OpenCore.efi'
    #   'PciRoot(0x0)/Pci(0x1A,0x7)/USB(0x0,0x0)/USB(0x1,0x0)/\EFI\OC\OpenCore.efi'
    # return:
    #   'C0778F23-3765-4C8E-9BFA-D60C839E7D2D'
    #   '4E929909-2074-43BA-9773-61EBC110A670'
    #   'None'

    if device_path:
        if not any(partition in device_path for partition in ["GPT", "MBR"]):
            return None
        device_path_array = device_path.split("/")
        # we can always assume [-1] is 'EFI\OC\OpenCore.efi'
        if len(device_path_array) >= 2:
            device_path_stripped = device_path_array[-2]
            device_path_root_array = device_path_stripped.split(",")
            if len(device_path_root_array) > 2:
                return device_path_root_array[2]
    return None


def find_disk_off_uuid(uuid):
    # Find disk by UUID
    disk_list = None
    try:
        disk_list = plistlib.loads(subprocess.run(["/usr/sbin/diskutil", "info", "-plist", uuid], stdout=subprocess.PIPE).stdout)
    except TypeError:
        pass
    if disk_list:
        try:
            return disk_list["DeviceIdentifier"]
        except KeyError:
            pass
    return None

def get_free_space(disk=None):
    """
    Get free space on disk in bytes

    Parameters:
        disk (str): Path to mounted disk (or folder on disk)

    Returns:
        int: Free space in bytes
    """
    if disk is None:
        disk = "/"

    total, used, free = shutil.disk_usage(disk)
    return free

def grab_mount_point_from_disk(disk):
    result = subprocess.run(["/usr/sbin/diskutil", "info", "-plist", disk], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0 or not result.stdout.strip():
        return ""
    try:
        data = plistlib.loads(result.stdout)
    except (plistlib.InvalidFileException, TypeError):
        return ""
    return data.get("MountPoint", "")

def monitor_disk_output(disk):
    # Returns MB written on drive
    output = subprocess.check_output(["/usr/sbin/iostat", "-Id", disk], stderr=subprocess.DEVNULL)
    tokens = output.decode("utf-8", errors="replace").split()
    if len(tokens) < 4:
        raise ValueError(f"No iostat counters for {disk}")
    return tokens[-1]


def check_boot_mode():
    # Check whether we're in Safe Mode or not
    system_profiler = Path("/usr/sbin/system_profiler")
    if not system_profiler.exists():
        return None
    try:
        result = subprocess.run([str(system_profiler), "SPSoftwareDataType"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if result.returncode != 0 or not result.stdout:
            return None
        sys_plist = plistlib.loads(result.stdout)
        return sys_plist[0]["_items"][0]["boot_mode"]
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, plistlib.InvalidFileException):
        return None


def check_cli_args():
    parser = argparse.ArgumentParser(
        description="OpenCore Legacy Patcher T2 — OpenCore EFI builder and SSV-safe Wi-Fi helper for Tahoe-dropped Apple T2 Macs."
    )
    parser.add_argument("--build", help="Build OpenCore EFI configuration", action="store_true", required=False)
    parser.add_argument("--model", action="store", help="Target Tahoe-dropped Apple T2 Mac model (e.g. MacBookAir8,2)", required=False)
    parser.add_argument("--verbose", help="Enable verbose boot (-v)", action="store_true", required=False)
    parser.add_argument("--debug_oc", help="Enable OpenCore DEBUG variant and logging", action="store_true", required=False)
    parser.add_argument("--debug_kext", help="Enable DEBUG kexts and DebugEnhancer", action="store_true", required=False)
    parser.add_argument("--hide_picker", help="Hide OpenCore boot picker", action="store_true", required=False)
    parser.add_argument("--vault", help="Enable OpenCore Vaulting", action="store_true", required=False)

    # T2 SSV-safe Wi-Fi firmware staging and pre-flight args
    parser.add_argument("--t2_preflight", help="Run read-only Apple T2 pre-flight check against the live host", action="store_true", required=False)
    parser.add_argument("--stage_t2_wifi", "--stage_t2_wifi_firmware", dest="stage_t2_wifi", help="Stage verified local pre-Tahoe donor Wi-Fi firmware into /usr/local/share/firmware/wifi (SSV-safe)", action="store_true", required=False)
    parser.add_argument("--t2_wifi_source", action="store", help="Explicit pre-Tahoe volume or firmware folder for --stage_t2_wifi", required=False)
    parser.add_argument("--t2_wifi_target", action="store", help="Target macOS volume root for --stage_t2_wifi (default /)", required=False)

    # Validation and GUI launch args
    parser.add_argument("--validate", help="Run OpenCore EFI validation suite for CI", action="store_true", required=False)
    parser.add_argument("--update_installed", help="Prompt user to finish updating via GUI", action="store_true", required=False)
    parser.add_argument("--reset_first_launch", help="Reset first launch status and show the welcome modal", action="store_true", required=False)

    args = parser.parse_args()
    if not (
        args.build or
        args.validate or
        args.stage_t2_wifi or
        args.t2_preflight
    ):
        return None
    return args
