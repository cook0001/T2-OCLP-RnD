import io
import os
import plistlib
import subprocess
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

try:
    from tests._linux_stubs import install_linux_stubs_if_needed, install_wx_stubs_if_needed
except ModuleNotFoundError:
    from _linux_stubs import install_linux_stubs_if_needed, install_wx_stubs_if_needed

install_linux_stubs_if_needed()
install_wx_stubs_if_needed()

from opencore_legacy_patcher import constants
from opencore_legacy_patcher.support import (
    install,
    macos_installer_handler,
    reroute_payloads,
    subprocess_wrapper,
    utilities,
)
from opencore_legacy_patcher.wx_gui import (
    gui_entry,
    gui_macos_installer_flash,
    gui_main_menu,
    gui_settings,
    gui_support,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


class ProgressAndCopyUtilitiesTests(unittest.TestCase):
    def test_seconds_to_readable_time_formats_cleanly(self) -> None:
        self.assertEqual(utilities.seconds_to_readable_time(-1), "Calculating...")
        self.assertEqual(utilities.seconds_to_readable_time(float("nan")), "Calculating...")
        self.assertEqual(utilities.seconds_to_readable_time(float("inf")), "Calculating...")
        self.assertEqual(utilities.seconds_to_readable_time(None), "Calculating...")
        self.assertEqual(utilities.seconds_to_readable_time(0), "< 1s")
        self.assertEqual(utilities.seconds_to_readable_time(42), "42s")
        self.assertEqual(utilities.seconds_to_readable_time(252), "4m 12s")
        self.assertEqual(utilities.seconds_to_readable_time(3600), "1h 00m")
        self.assertEqual(utilities.seconds_to_readable_time(3840), "1h 04m")
        self.assertEqual(utilities.seconds_to_readable_time(90000), "1d 1h")
        self.assertEqual(utilities.seconds_to_readable_time(86400), "1d")
        self.assertEqual(utilities.seconds_to_readable_time(35 * 86400), "Over a month")
        self.assertEqual(utilities.seconds_to_readable_time(400 * 86400), "Over a year")

        for val in (0, 5, 65, 3665, 86400, 90000):
            formatted = utilities.seconds_to_readable_time(val)
            self.assertEqual(formatted, formatted.strip())

    def test_progress_tracker_percent_smoothing_stall_and_eta(self) -> None:
        tracker = utilities.ProgressTracker(total=1000.0, alpha=0.5, stall_threshold=5.0)
        tracker.reset(total=1000.0, now=100.0)
        self.assertEqual(tracker.percent(), 0.0)
        self.assertFalse(tracker.is_stalled(now=110.0))
        self.assertEqual(tracker.eta_seconds(now=101.0), -1.0)

        tracker.update(200.0, now=102.0)
        self.assertAlmostEqual(tracker.percent(), 20.0)
        self.assertAlmostEqual(tracker.speed(now=102.0), 100.0)
        self.assertAlmostEqual(tracker.eta_seconds(now=102.0), 8.0)
        self.assertEqual(tracker.eta_text(now=102.0), "8s")

        tracker.update(200.0, now=108.0)
        self.assertTrue(tracker.is_stalled(now=108.0))
        self.assertLess(tracker.speed(now=108.0), 100.0)

        tracker.update(1500.0, now=110.0)
        self.assertEqual(tracker.percent(), 100.0)
        self.assertFalse(tracker.is_stalled(now=120.0))
        self.assertEqual(tracker.eta_seconds(now=110.0), 0.0)

    def test_copy_file_and_directory_with_progress_and_cancellation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "source.bin"
            dst = tmp_path / "dest.bin"
            payload = os.urandom(300_000)
            src.write_bytes(payload)

            updates_seen = []
            ok = utilities.copy_file_with_progress(
                src,
                dst,
                chunk_size=65_536,
                unbuffered=False,
                on_progress=lambda done, total: updates_seen.append((done, total)),
            )
            self.assertTrue(ok)
            self.assertEqual(dst.read_bytes(), payload)
            self.assertEqual(updates_seen[0], (0, len(payload)))
            self.assertEqual(updates_seen[-1], (len(payload), len(payload)))
            self.assertGreaterEqual(len(updates_seen), 5)

            cancel = threading.Event()
            dst_cancel = tmp_path / "cancelled.bin"

            def _cancel_after_first(done: int, _total: int) -> None:
                if done > 0:
                    cancel.set()

            ok_cancel = utilities.copy_file_with_progress(
                src,
                dst_cancel,
                chunk_size=65_536,
                unbuffered=False,
                on_progress=_cancel_after_first,
                cancel_event=cancel,
            )
            self.assertFalse(ok_cancel)
            self.assertFalse(dst_cancel.exists())

            src_dir = tmp_path / "tree_src"
            (src_dir / "nested").mkdir(parents=True)
            (src_dir / "a.bin").write_bytes(b"a" * 50_000)
            (src_dir / "nested" / "b.bin").write_bytes(b"b" * 70_000)
            os.symlink("a.bin", src_dir / "link_a")

            dst_dir = tmp_path / "tree_dst"
            dir_progress = []
            ok_dir = utilities.copy_directory_with_progress(
                src_dir,
                dst_dir,
                chunk_size=32_768,
                unbuffered=False,
                on_progress=lambda done, total: dir_progress.append((done, total)),
            )
            self.assertTrue(ok_dir)
            self.assertEqual((dst_dir / "a.bin").read_bytes(), b"a" * 50_000)
            self.assertEqual((dst_dir / "nested" / "b.bin").read_bytes(), b"b" * 70_000)
            self.assertTrue((dst_dir / "link_a").is_symlink())
            self.assertEqual(os.readlink(dst_dir / "link_a"), "a.bin")
            self.assertEqual(dir_progress[-1], (120_000, 120_000))

    def test_hdiutil_verify_with_progress_streams_percent_messages_and_cancels(self) -> None:
        stream_data = (
            b"MESSAGE:Initializing...\n"
            b"PERCENT:12.5\n"
            b"Checksumming Protective Master Boot Record (MBR : 0)\n"
            b"PERCENT:75.0\n"
            b"PERCENT:100.0\n"
            b"MESSAGE:Finishing...\n"
        )

        class _FakeProc:
            def __init__(self, data: bytes, rc: int = 0) -> None:
                self.stdout = io.BytesIO(data)
                self._rc = rc
                self.terminated = False

            def poll(self):
                return self._rc

            def wait(self):
                return self._rc

            def terminate(self):
                self.terminated = True
                self._rc = -15

        pcts = []
        msgs = []
        with mock.patch("opencore_legacy_patcher.support.utilities.subprocess.Popen", return_value=_FakeProc(stream_data, 0)) as popen_mock:
            rc, out, cancelled = utilities.hdiutil_verify_with_progress(
                "/tmp/SharedSupport.dmg",
                on_progress=pcts.append,
                on_message=msgs.append,
            )

        self.assertEqual(rc, 0)
        self.assertFalse(cancelled)
        self.assertEqual(pcts, [12.5, 75.0, 100.0])
        self.assertIn("Initializing...", msgs)
        self.assertIn("Checksumming Protective Master Boot Record (MBR : 0)", msgs)
        self.assertIn("PERCENT:100.0", out)
        self.assertEqual(popen_mock.call_args.args[0], ["/usr/bin/hdiutil", "verify", "-puppetstrings", "/tmp/SharedSupport.dmg"])

    def test_parse_installer_and_createinstallmedia_lines(self) -> None:
        self.assertEqual(utilities.parse_installer_progress_line("installer:%42.750000"), (42.75, None))
        self.assertEqual(utilities.parse_installer_progress_line("installer:PHASE:Writing files..."), (None, "Writing files..."))
        self.assertEqual(utilities.parse_installer_progress_line("installer:STATUS:Moving items into place"), (None, "Moving items into place"))
        self.assertEqual(utilities.parse_installer_progress_line("unrelated log"), (None, None))

        self.assertEqual(utilities.parse_createinstallmedia_line("Erasing disk: 0%... 10%... 100%"), (None, "Erasing USB drive..."))
        self.assertEqual(utilities.parse_createinstallmedia_line("Copying to disk: 0%... 30%... 60%"), (60.0, "Copying macOS installer to USB drive..."))
        self.assertEqual(utilities.parse_createinstallmedia_line("Making disk bootable..."), (None, "Making USB drive bootable..."))
        self.assertEqual(utilities.parse_createinstallmedia_line("Copying boot files..."), (None, "Copying boot files..."))
        pct, msg = utilities.parse_createinstallmedia_line('Install media now available at "/Volumes/Install macOS Tahoe"')
        self.assertEqual(pct, 100.0)
        self.assertIn("Install media now available at", msg)

    def test_sleep_inhibitor_refcount_keeps_caffeinate_until_last_release(self) -> None:
        utilities.enable_sleep_after_running(force=True)
        fake_proc = mock.MagicMock()
        with mock.patch("opencore_legacy_patcher.support.utilities.subprocess.Popen", return_value=fake_proc) as popen_mock:
            utilities.disable_sleep_while_running()
            utilities.disable_sleep_while_running()
            popen_mock.assert_called_once()

            utilities.enable_sleep_after_running()
            fake_proc.kill.assert_not_called()

            utilities.enable_sleep_after_running()
            fake_proc.kill.assert_called_once()
            self.assertIsNone(utilities.sleep_process)

    def test_suppress_volume_spotlight_creates_marker_and_calls_mdutil(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vol = Path(tmp)
            with mock.patch("opencore_legacy_patcher.support.utilities.subprocess.run") as run_mock:
                utilities.suppress_volume_spotlight(vol)
            self.assertTrue((vol / ".metadata_never_index").exists())
            run_mock.assert_called_once()
            self.assertEqual(run_mock.call_args.args[0], ["/usr/bin/mdutil", "-i", "off", str(vol)])


class SubprocessStreamingTests(unittest.TestCase):
    def test_stream_pipe_lines_flushes_cr_and_lf_incrementally(self) -> None:
        buf = io.BytesIO(b"Erasing disk: 0%\rCopying to disk: 20%\rCopying to disk: 100%\nMaking disk bootable...\n")
        collected = []
        lines = []
        subprocess_wrapper._stream_pipe_lines(buf, collected, lines.append)
        self.assertEqual(
            lines,
            [
                "Erasing disk: 0%",
                "Copying to disk: 20%",
                "Copying to disk: 100%",
                "Making disk bootable...",
            ],
        )
        self.assertIn("Making disk bootable...", "".join(collected))

    def test_run_as_root_streaming_euid_zero_and_osascript_tail(self) -> None:
        lines = []
        with tempfile.TemporaryDirectory() as tmp:
            fake_bin = Path(tmp) / "tool"
            fake_bin.write_text("#!/bin/sh\n")
            fake_res = subprocess.CompletedProcess([str(fake_bin)], 0, "ok\n", "")
            with (
                mock.patch("opencore_legacy_patcher.support.subprocess_wrapper.os.geteuid", return_value=0),
                mock.patch("opencore_legacy_patcher.support.subprocess_wrapper._run_popen_streaming", return_value=fake_res) as popen_stream,
            ):
                res = subprocess_wrapper.run_as_root_streaming([str(fake_bin), "--flag"], on_line=lines.append)
            self.assertEqual(res.returncode, 0)
            popen_stream.assert_called_once_with([str(fake_bin), "--flag"], on_line=lines.append)

        seen_tail = []
        created_paths = []

        def _fake_osascript(argv, **_kwargs):
            script_str = argv[2]
            marker = "> "
            idx = script_str.rfind(marker)
            log_file = script_str[idx + len(marker):].split(" 2>&1")[0].strip("'\"")
            created_paths.append(Path(log_file))
            Path(log_file).write_text("installer:%50.0\ninstaller:PHASE:Finishing\n", encoding="utf-8")
            return subprocess.CompletedProcess(argv, 0, "", "")

        with mock.patch("opencore_legacy_patcher.support.subprocess_wrapper.subprocess.run", side_effect=_fake_osascript):
            res2 = subprocess_wrapper._run_osascript_streaming(["/bin/echo", "hi"], on_line=seen_tail.append)

        self.assertEqual(res2.returncode, 0)
        self.assertIn("installer:%50.0", seen_tail)
        self.assertIn("installer:PHASE:Finishing", seen_tail)
        self.assertTrue(created_paths and not created_paths[0].exists())


class PayloadRouterAndStagingTests(unittest.TestCase):
    def test_reroute_payloads_uses_stdinpass_and_keeps_writable_staging_on_mount_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app_root = Path(tmp) / "AppResources"
            app_root.mkdir()
            dmg_file = app_root / "payloads.dmg"
            dmg_file.write_bytes(b"fake dmg")

            c = constants.Constants()
            c.launcher_script = None
            c.launcher_binary = str(app_root / "OpenCore-Patcher")
            c.original_path = app_root

            attach_calls = []

            def _fake_run(cmd, **kwargs):
                if "attach" in cmd:
                    attach_calls.append((cmd, kwargs))
                    return subprocess.CompletedProcess(cmd, 1, b"hdiutil: attach failed - Resource busy", b"")
                return subprocess.CompletedProcess(cmd, 0, plistlib.dumps({"images": []}), b"")

            with mock.patch("opencore_legacy_patcher.support.reroute_payloads.subprocess.run", side_effect=_fake_run):
                router = reroute_payloads.RoutePayloadDiskImage(c)

            try:
                self.assertEqual(len(attach_calls), 1)
                cmd, kwargs = attach_calls[0]
                self.assertIn("-stdinpass", cmd)
                self.assertNotIn("-passphrase", cmd)
                self.assertEqual(kwargs.get("input"), b"password\0")
                self.assertIn("Resource busy", c.payload_mount_error)
                self.assertTrue(c.current_path.is_dir())
                self.assertTrue(os.access(c.current_path, os.W_OK))
                self.assertNotEqual(c.staging_path, c.payload_path)
                self.assertEqual(c.staging_path.parent, c.current_path)
                c.staging_path.mkdir(parents=True, exist_ok=True)
                self.assertTrue(c.staging_path.is_dir())
                self.assertIs(c._payload_router, router)
                router.unmount()
                router.unmount()
            finally:
                if router.temp_dir is not None:
                    router.temp_dir.cleanup()

    def test_reroute_payloads_unmount_is_idempotent_after_successful_mount(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app_root = Path(tmp) / "AppResources"
            app_root.mkdir()
            (app_root / "payloads.dmg").write_bytes(b"fake dmg")

            c = constants.Constants()
            c.launcher_script = None
            c.launcher_binary = str(app_root / "OpenCore-Patcher")
            c.original_path = app_root

            detach_calls = []

            def _fake_run(cmd, **kwargs):
                if "attach" in cmd:
                    return subprocess.CompletedProcess(cmd, 0, b"", b"")
                if "info" in cmd:
                    shadow = str(c.current_path / "payloads_overlay")
                    plist_out = plistlib.dumps({
                        "images": [{
                            "image-path": str(app_root / "payloads.dmg"),
                            "shadow-path": shadow,
                            "system-entities": [{"dev-entry": "/dev/disk9"}],
                        }]
                    })
                    return subprocess.CompletedProcess(cmd, 0, plist_out, b"")
                if "detach" in cmd:
                    detach_calls.append(cmd)
                    return subprocess.CompletedProcess(cmd, 0, b"", b"")
                return subprocess.CompletedProcess(cmd, 0, b"", b"")

            with (
                mock.patch("opencore_legacy_patcher.support.reroute_payloads.subprocess.run", side_effect=_fake_run),
                mock.patch("opencore_legacy_patcher.support.reroute_payloads.atexit.register"),
            ):
                router = reroute_payloads.RoutePayloadDiskImage(c)
                try:
                    self.assertTrue(router._mounted)
                    self.assertEqual(c.payload_mount_error, "")
                    detach_calls.clear()
                    router.unmount()
                    router.unmount()
                    self.assertEqual(len(detach_calls), 1)
                    self.assertIn("/dev/disk9", detach_calls[0])
                finally:
                    if router.temp_dir is not None:
                        router.temp_dir.cleanup()


class GuiLifecycleAndInstallerTests(unittest.TestCase):
    def test_ci_workflow_retention_days_is_30(self) -> None:
        yml = (REPO_ROOT / ".github/workflows/build-app-wxpython.yml").read_text(encoding="utf-8")
        self.assertNotIn("retention-days: 3\n", yml)
        self.assertGreaterEqual(yml.count("retention-days: 30"), 2)

    def test_thread_handler_ignores_closed_or_deleted_text_ctrl(self) -> None:
        class _DeadTextCtrl:
            def __init__(self, deleted: bool = False, raise_err: bool = False) -> None:
                self._deleted = deleted
                self._raise = raise_err
                self.lines = []

            def IsBeingDeleted(self) -> bool:
                return self._deleted

            def AppendText(self, text: str) -> None:
                if self._raise:
                    raise RuntimeError("wrapped C/C++ object of type TextCtrl has been deleted")
                self.lines.append(text)

        live_ctrl = _DeadTextCtrl()
        with mock.patch("opencore_legacy_patcher.wx_gui.gui_support.wx.CallAfter", side_effect=lambda fn, *a, **kw: fn(*a, **kw)):
            with gui_support.capture_logs(live_ctrl) as handler:
                handler.emit(gui_support.logging.LogRecord("t", 20, "", 0, "hello", (), None))
            self.assertEqual(live_ctrl.lines, ["hello\n"])
            handler.emit(gui_support.logging.LogRecord("t", 20, "", 0, "after", (), None))
            self.assertEqual(live_ctrl.lines, ["hello\n"])

        with mock.patch("opencore_legacy_patcher.wx_gui.gui_support.wx.CallAfter", side_effect=AssertionError("No wx.App created yet")):
            h_no_app = gui_support.ThreadHandler(live_ctrl)
            h_no_app.emit(gui_support.logging.LogRecord("t", 20, "", 0, "late", (), None))

        deleted_ctrl = _DeadTextCtrl(deleted=True)
        h2 = gui_support.ThreadHandler(deleted_ctrl)
        h2._append_safe(deleted_ctrl, "x\n")
        self.assertEqual(deleted_ctrl.lines, [])

        err_ctrl = _DeadTextCtrl(raise_err=True)
        h3 = gui_support.ThreadHandler(err_ctrl)
        h3._append_safe(err_ctrl, "x\n")

    def test_entry_point_on_close_frame_is_idempotent_without_wx_yield(self) -> None:
        c = constants.Constants()
        ep = gui_entry.EntryPoint(c)
        fake_frame = mock.MagicMock()
        fake_frame.IsBeingDeleted.return_value = False
        fake_app = mock.MagicMock()
        ep.frame = fake_frame
        ep.app = fake_app

        with mock.patch("opencore_legacy_patcher.wx_gui.gui_entry.wx.Yield", side_effect=AssertionError("must not yield during teardown")):
            ep.OnCloseFrame()
            ep.OnCloseFrame()

        self.assertTrue(fake_frame._closing)
        fake_frame.SetTransparent.assert_called_once_with(0)
        fake_frame.DestroyChildren.assert_called_once()
        fake_frame.Destroy.assert_called_once()
        fake_app.ExitMainLoop.assert_called_once()

    def test_entry_point_teardown_runs_on_close_before_payload_unmount(self) -> None:
        c = constants.Constants()
        c.commit_info = ("refs/tags/3.0.0", "2026-12-16", "")
        order = []

        class _FakeRouter:
            def unmount(self) -> None:
                order.append("unmount")

        c._payload_router = _FakeRouter()
        ep = gui_entry.EntryPoint(c)

        def _fake_close(event=None):
            order.append("close_frame")

        ep.OnCloseFrame = _fake_close
        ep._generate_base_data = lambda: setattr(ep, "app", mock.MagicMock())

        with (
            mock.patch("opencore_legacy_patcher.wx_gui.gui_entry.gui_main_menu.MainFrame"),
            mock.patch("opencore_legacy_patcher.wx_gui.gui_entry.atexit.register"),
        ):
            ep.start()

        self.assertEqual(order, ["close_frame", "unmount"])

    def test_main_frame_busy_guards_for_quit_settings_and_closing_navigate(self) -> None:
        frame = gui_main_menu.MainFrame.__new__(gui_main_menu.MainFrame)
        frame.constants = constants.Constants()
        frame._busy_stack = []
        frame._busy_reason = ""
        frame._closing = False
        frame.Close = mock.MagicMock()
        frame.navigate = mock.MagicMock()

        frame.set_busy(True, "creating macOS installer")
        with mock.patch("opencore_legacy_patcher.wx_gui.gui_main_menu.wx.MessageBox") as mock_msg:
            frame.request_quit()
            frame.open_settings()
        self.assertEqual(mock_msg.call_count, 2)
        frame.Close.assert_not_called()
        frame.navigate.assert_not_called()

        frame.set_busy(False)
        frame.request_quit()
        frame.open_settings()
        frame.Close.assert_called_once()
        frame.navigate.assert_called_once_with("settings")

        frame2 = gui_main_menu.MainFrame.__new__(gui_main_menu.MainFrame)
        frame2._closing = True
        frame2.go_home = mock.MagicMock()
        gui_main_menu.MainFrame.navigate(frame2, "home")
        frame2.go_home.assert_not_called()

    def test_home_panel_status_summary_host_vs_native_t2_vs_override(self) -> None:
        hp = gui_main_menu.HomePanel.__new__(gui_main_menu.HomePanel)
        c = constants.Constants()
        c.detected_os_version = "15.5"
        c.detected_os_build = "24F74"
        c.custom_model = None
        c.computer = types.SimpleNamespace(real_model="Macmini8,1", opencore_version="1.0.9")
        hp.constants = c
        self.assertEqual(hp._format_status_summary(), "macOS 15.5 (24F74) • Supported T2 Host • OpenCore 1.0.9")

        c.computer = types.SimpleNamespace(real_model="iMac20,1", opencore_version=None)
        self.assertEqual(
            hp._format_status_summary(),
            "macOS 15.5 (24F74) • Native Tahoe T2 Host (Select Target Model in Settings) • Native Boot",
        )

        c.computer = types.SimpleNamespace(real_model="Mac15,3", opencore_version=None)
        self.assertEqual(
            hp._format_status_summary(),
            "macOS 15.5 (24F74) • Select T2 Target Model in Settings • Native Boot",
        )

        c.custom_model = "MacBookPro15,1"
        self.assertEqual(
            hp._format_status_summary(),
            "macOS 15.5 (24F74) • Target Override (Host: Mac15,3) • Native Boot",
        )

    def test_flash_panel_validate_streams_hdiutil_progress(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mount_root = Path(tmp)
            app_dir = mount_root / "Install macOS Tahoe.app" / "Contents" / "SharedSupport"
            app_dir.mkdir(parents=True)
            (app_dir / "SharedSupport.dmg").write_bytes(b"dmg")

            panel = gui_macos_installer_flash.macOSInstallerFlashPanel.__new__(
                gui_macos_installer_flash.macOSInstallerFlashPanel
            )
            panel.constants = constants.Constants()

            pcts = []
            msgs = []

            def _fake_verify(dmg_path, *, on_progress=None, on_message=None, cancel_event=None):
                self.assertTrue(str(dmg_path).endswith("SharedSupport.dmg"))
                on_message("Checksumming SharedSupport.dmg")
                on_progress(50.0)
                on_progress(100.0)
                return 0, "verified", False

            with (
                mock.patch("opencore_legacy_patcher.wx_gui.gui_macos_installer_flash.gui_support.wait_for_thread", side_effect=lambda t: t.join()),
                mock.patch("opencore_legacy_patcher.wx_gui.gui_macos_installer_flash.utilities.grab_mount_point_from_disk", return_value=str(mount_root)),
                mock.patch("opencore_legacy_patcher.wx_gui.gui_macos_installer_flash.utilities.hdiutil_verify_with_progress", side_effect=_fake_verify),
            ):
                err = panel._validate_installer_pkg(
                    "/dev/disk4",
                    on_progress=pcts.append,
                    on_message=msgs.append,
                )

            self.assertEqual(err, "")
            self.assertEqual(pcts, [50.0, 100.0])
            self.assertIn("Checksumming SharedSupport.dmg", msgs)

    def test_settings_spinctrl_ignores_events_during_page_build(self) -> None:
        panel = gui_settings.SettingsPanel.__new__(gui_settings.SettingsPanel)
        panel.oc_settings_changed = False
        panel._building_pages = True
        panel.settings = {"Boot": {"Timeout": {"variable": "oc_timeout"}}}
        evt = mock.MagicMock()

        panel._on_spinctrl(evt, "Boot", "Timeout")
        self.assertFalse(panel.oc_settings_changed)

    def test_install_macos_installer_streams_verbose_progress_and_checks_space(self) -> None:
        pcts = []
        phases = []

        def _fake_stream(cmd, on_line=None):
            self.assertIn("-verboseR", cmd)
            if on_line:
                on_line("installer:PHASE:Writing files...")
                on_line("installer:%55.5")
            return subprocess.CompletedProcess(cmd, 0, "ok", "")

        with tempfile.TemporaryDirectory() as pkg_tmp:
            fake_pkg = Path(pkg_tmp) / "InstallAssistant.pkg"
            fake_pkg.write_bytes(b"pkg-data")
            with mock.patch("opencore_legacy_patcher.support.macos_installer_handler.subprocess_wrapper.run_as_root_streaming", side_effect=_fake_stream):
                ok = macos_installer_handler.InstallerCreation().install_macOS_installer(
                    fake_pkg,
                    on_progress=pcts.append,
                    on_phase=phases.append,
                )
        self.assertTrue(ok)
        self.assertEqual(pcts, [55.5])
        self.assertEqual(phases, ["Writing files..."])

        with tempfile.TemporaryDirectory() as empty_tmp:
            self.assertFalse(macos_installer_handler.InstallerCreation().install_macOS_installer(Path(empty_tmp) / "Missing.pkg"))
            tight_pkg = Path(empty_tmp) / "InstallAssistant.pkg"
            tight_pkg.write_bytes(b"0" * 1024)
            with mock.patch(
                "opencore_legacy_patcher.support.macos_installer_handler.shutil.disk_usage",
                return_value=types.SimpleNamespace(total=2048, used=1536, free=512),
            ):
                self.assertFalse(macos_installer_handler.InstallerCreation().install_macOS_installer(tight_pkg))

    def test_generate_installer_creation_script_whole_disk_and_single_partition(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            app_dir = tmp_path / "Install macOS Tahoe.app" / "Contents" / "Resources"
            app_dir.mkdir(parents=True)
            (app_dir / "createinstallmedia").write_text("#!/bin/sh\n")

            real_run = subprocess.run

            def _run_allow_copy(cmd, *args, **kwargs):
                if cmd and cmd[0] == "/usr/bin/codesign":
                    return subprocess.CompletedProcess(cmd, 0, b"", b"")
                return real_run(cmd, *args, **kwargs)

            with mock.patch(
                "opencore_legacy_patcher.support.macos_installer_handler.subprocess.run",
                side_effect=_run_allow_copy,
            ):
                ok = macos_installer_handler.InstallerCreation().generate_installer_creation_script(
                    tmp_path,
                    str(tmp_path / "Install macOS Tahoe.app"),
                    "/dev/disk4",
                )
            self.assertTrue(ok)
            script = (tmp_path / "Installer.sh").read_text(encoding="utf-8")
            self.assertIn("diskutil eraseDisk HFS+ OCLP-Installer /dev/disk4", script)
            self.assertIn("mdutil -i off", script)
            self.assertIn(".metadata_never_index", script)

            # Single-partition GPT mode erases only the selected slice
            with mock.patch(
                "opencore_legacy_patcher.support.macos_installer_handler.subprocess.run",
                side_effect=_run_allow_copy,
            ):
                ok_part = macos_installer_handler.InstallerCreation().generate_installer_creation_script(
                    tmp_path,
                    str(tmp_path / "Install macOS Tahoe.app"),
                    "/dev/disk4",
                    target_partition="/dev/disk4s3",
                )
            self.assertTrue(ok_part)
            part_script = (tmp_path / "Installer.sh").read_text(encoding="utf-8")
            self.assertIn("diskutil eraseVolume JHFS+ OCLP-Installer /dev/disk4s3", part_script)
            self.assertNotIn("eraseDisk", part_script)

            # Cross-disk partition mismatch is rejected cleanly
            self.assertFalse(
                macos_installer_handler.InstallerCreation().generate_installer_creation_script(
                    tmp_path,
                    str(tmp_path / "Install macOS Tahoe.app"),
                    "/dev/disk4",
                    target_partition="/dev/disk5s3",
                )
            )

    def test_windows_bootloader_detection_on_shared_esp(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mount = Path(tmp)
            self.assertFalse(install.disk_installation.has_windows_bootloader(mount))
            boot_dir = mount / "EFI" / "Microsoft" / "Boot"
            boot_dir.mkdir(parents=True)
            (boot_dir / "bootmgfw.efi").write_bytes(b"MZ")
            self.assertTrue(install.disk_installation.has_windows_bootloader(mount))


if __name__ == "__main__":
    unittest.main()
