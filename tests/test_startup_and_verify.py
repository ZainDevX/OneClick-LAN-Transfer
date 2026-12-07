"""Checks for elevation safety, IP verification, and non-blocking startup."""

import os
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path

from app.adapter_detection import conflict_in_snapshot, wait_for_ipv4
from app.host import format_host_error
from app.network_manager import NetworkApplyResult
from app.permissions import (
    HELPER_FLAG,
    LAUNCHED_ELEVATED_FLAG,
    PrivilegedCommand,
    admin_launch_action,
    command_is_allowed,
    run_command_capturing,
    run_privileged_commands,
)
from ui.adapter_directory import is_cache_fresh


class TestCommandSafety(unittest.TestCase):
    def test_allows_netsh_and_profile_only(self):
        self.assertTrue(command_is_allowed(
            'netsh interface ipv4 set address name="Ethernet" source=static address=192.168.50.1 mask=255.255.255.0 gateway=none'
        ))
        self.assertTrue(command_is_allowed(
            'netsh advfirewall firewall add rule name="OneClickLAN_Direct_Transfer" dir=in action=allow protocol=TCP localport=52428'
        ))
        self.assertTrue(command_is_allowed(
            'powershell -NoProfile -Command "Set-NetConnectionProfile -InterfaceAlias \'Ethernet\' -NetworkCategory Private"'
        ))
        self.assertFalse(command_is_allowed('netsh interface ipv4 set address name="Ethernet" & calc.exe'))
        self.assertFalse(command_is_allowed("cmd /c exit 7"))

    def test_captures_real_exit_code(self):
        ok = run_command_capturing("cmd /c exit 0", label="ok")
        failed = run_command_capturing("cmd /c exit 7", label="fail")
        self.assertTrue(ok.ok)
        self.assertEqual(ok.returncode, 0)
        self.assertFalse(failed.ok)
        self.assertEqual(failed.returncode, 7)


class TestIpVerification(unittest.TestCase):
    def test_conflict_ignores_self_and_down_adapters(self):
        snapshot = [
            ("Ethernet", False, ["192.168.50.1"]),
            ("Wi-Fi", True, ["10.0.0.5"]),
            ("vEthernet", True, ["192.168.50.20"]),
        ]
        self.assertEqual(conflict_in_snapshot("192.168.50.1", "Ethernet", snapshot), "vEthernet")
        self.assertIsNone(conflict_in_snapshot("192.168.50.1", "vEthernet", snapshot))

    def test_wait_returns_as_soon_as_address_appears(self):
        seen = {"calls": 0}

        def reader():
            seen["calls"] += 1
            if seen["calls"] < 3:
                return ["169.254.136.183"]
            return ["192.168.50.1"]

        started = time.perf_counter()
        verified, found = wait_for_ipv4(
            "Ethernet",
            "192.168.50.1",
            timeout=2.0,
            interval=0.01,
            read_addresses=reader,
        )
        elapsed = time.perf_counter() - started
        self.assertTrue(verified)
        self.assertEqual(found, ["192.168.50.1"])
        self.assertLess(elapsed, 1.0)
        self.assertEqual(seen["calls"], 3)

    def test_wait_reports_timeout_without_claiming_success(self):
        verified, found = wait_for_ipv4(
            "Ethernet",
            "192.168.50.1",
            timeout=0.05,
            interval=0.01,
            read_addresses=lambda: ["169.254.136.183"],
        )
        self.assertFalse(verified)
        self.assertEqual(found, ["169.254.136.183"])
        result = NetworkApplyResult(False, False, "not assigned")
        self.assertFalse(result.ok)

    def test_bind_error_explains_missing_address(self):
        try:
            raise OSError(10049, "assigned", None, 10049)
        except OSError as exc:
            exc.winerror = 10049
            text = format_host_error(exc, "192.168.50.1", 52428)
        self.assertIn("10049", text)
        self.assertIn("192.168.50.1", text)

    def test_wait_waits_past_dad_tentative_until_bindable(self):
        """Regression test: psutil sees Tentative IP immediately, but Winsock bind fails until Preferred."""
        bind_polls = {"count": 0}

        def fake_bindable(ip: str) -> bool:
            self.assertEqual(ip, "192.168.50.1")
            bind_polls["count"] += 1
            return bind_polls["count"] >= 4

        verified, found = wait_for_ipv4(
            "Ethernet",
            "192.168.50.1",
            timeout=2.0,
            interval=0.01,
            read_addresses=lambda: ["192.168.50.1"],
            require_bindable=True,
            is_bindable=fake_bindable,
        )
        self.assertTrue(verified)
        self.assertEqual(found, ["192.168.50.1"])
        self.assertEqual(bind_polls["count"], 4)

    def test_wait_times_out_when_address_stays_unusable(self):
        verified, found = wait_for_ipv4(
            "Ethernet",
            "192.168.50.1",
            timeout=0.05,
            interval=0.01,
            read_addresses=lambda: ["192.168.50.1"],
            require_bindable=True,
            is_bindable=lambda _ip: False,
        )
        self.assertFalse(verified)
        self.assertEqual(found, ["192.168.50.1"])

    def test_firewall_command_covers_direct_cable_and_stays_allowed(self):
        from app.firewall_manager import firewall_add_command

        cmd = firewall_add_command(52428, local_ip="192.168.50.1")
        self.assertTrue(command_is_allowed(cmd))
        self.assertIn("localip=192.168.50.1", cmd)
        self.assertIn("remoteip=localsubnet", cmd)
        self.assertIn("profile=any", cmd)

    def test_recv_line_leaves_trailing_binary_bytes_untouched(self):
        import socket
        from app.authentication import recv_line

        left, right = socket.socketpair()
        try:
            binary_tail = b"\xff\xfe\x00\x89PNG\r\n\x1a\n\xde\xad\xbe\xef"
            left.sendall(b'{"status":"READY"}\n' + binary_tail)
            header = recv_line(right)
            self.assertEqual(header, '{"status":"READY"}\n')
            remaining = right.recv(len(binary_tail))
            self.assertEqual(remaining, binary_tail)
        finally:
            left.close()
            right.close()

    def test_host_view_shows_adapter_ip_and_preserves_error_banner(self):
        from PySide6.QtWidgets import QApplication
        from app.adapter_detection import AdapterConfig, AdapterInfo
        from app.network_manager import NetworkManager
        from ui.host_view import HostView
        import tempfile
        import shutil

        app = QApplication.instance() or QApplication([])
        tmp = Path(tempfile.mkdtemp())
        try:
            view = HostView(NetworkManager(backup_dir=tmp))
            adapter = AdapterInfo(
                name="Ethernet",
                interface_description="Realtek PCIe GbE Family Controller",
                interface_index=9,
                mac_address="8C-16-45-B4-4C-4B",
                status="Up",
                link_speed="1 Gbps",
                physical_media_type="802.3",
                is_connected=True,
                is_physical_ethernet=True,
                is_wifi=False,
                is_virtual=False,
                config=AdapterConfig(ipv4_address="192.168.50.1", subnet_mask="255.255.255.0", prefix_length=24),
            )
            view.apply_adapters([adapter])
            app.processEvents()
            self.assertEqual(view.service_pill.text(), "Connected")
            self.assertEqual(view.ip_value.text(), "192.168.50.1")
            self.assertEqual(view.link_speed_value.text(), "1 Gbps")

            # 10 Mbps negotiated link surfaces hardware cap warning clearly
            adapter.link_speed = "10 Mbps"
            view.apply_adapters([adapter])
            self.assertIn("10 Mbps", view.link_speed_value.text())
            self.assertIn("1.1 MB/s", view.link_speed_value.text())

            # Latching an error must not be overwritten by background apply_adapters
            view._error_latched = True
            view._set_service_status("Configuration failed", "bad", "192.168.50.1")
            view.apply_adapters([adapter])
            self.assertEqual(view.service_pill.text(), "Configuration failed")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_streaming_buffer_setting_removed_from_settings(self):
        from PySide6.QtWidgets import QApplication
        from app.network_manager import NetworkManager
        from app.settings_manager import DEFAULT_SETTINGS, SettingsManager
        from ui.settings_view import SettingsView
        import tempfile
        import shutil

        app = QApplication.instance() or QApplication([])
        tmp = Path(tempfile.mkdtemp())
        try:
            settings = SettingsManager(settings_file=tmp / "settings.json")
            view = SettingsView(settings, NetworkManager(backup_dir=tmp / "backups"))
            app.processEvents()
            self.assertFalse(hasattr(view, "chunk_combo"))
            self.assertNotIn("chunk_size_kb", DEFAULT_SETTINGS)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestCache(unittest.TestCase):
    def test_ttl_expires(self):
        now = 100.0
        self.assertFalse(is_cache_fresh(0, now, ttl=8))
        self.assertTrue(is_cache_fresh(now - 3, now, ttl=8))
        self.assertFalse(is_cache_fresh(now - 9, now, ttl=8))


class TestAdminLaunch(unittest.TestCase):
    def test_packaged_exe_relaunches_until_it_is_admin(self):
        self.assertEqual(admin_launch_action(True, False, ["OneClickLAN.exe"]), "relaunch")
        self.assertEqual(admin_launch_action(True, True, ["OneClickLAN.exe"]), "continue")
        self.assertEqual(
            admin_launch_action(True, False, ["OneClickLAN.exe", LAUNCHED_ELEVATED_FLAG]),
            "abort",
        )

    def test_helper_and_development_runs_stay_put(self):
        self.assertEqual(
            admin_launch_action(True, False, ["OneClickLAN.exe", HELPER_FLAG, "job", "result"]),
            "continue",
        )
        self.assertEqual(admin_launch_action(False, False, ["main.py"]), "continue")

    def test_admin_process_does_not_open_another_prompt(self):
        with patch("app.permissions.is_admin", return_value=True), \
                patch("app.permissions.execute_commands", return_value=[]) as execute, \
                patch("app.permissions._launch_elevated_helper") as launch:
            run_privileged_commands([
                PrivilegedCommand(command="netsh interface ipv4 show interfaces", required=True, label="show"),
            ])
        launch.assert_not_called()
        execute.assert_called_once()

    def test_packaged_spec_requests_administrator(self):
        spec = Path(__file__).resolve().parents[1].joinpath("OneClickLAN.spec").read_text(encoding="utf-8")
        self.assertIn("uac_admin=True", spec)


class TestStartupDoesNotScan(unittest.TestCase):
    def test_window_constructs_without_adapter_scan(self):
        from PySide6.QtWidgets import QApplication
        from app.main_window import MainWindow

        app = QApplication.instance() or QApplication([])
        with patch("ui.adapter_directory.get_physical_ethernet_adapters", return_value=[]) as scan:
            started = time.perf_counter()
            window = MainWindow()
            window.show()
            app.processEvents()
            construct_seconds = time.perf_counter() - started
            self.assertEqual(scan.call_count, 0)
            self.assertLess(construct_seconds, 2.0)

            window.start_adapter_detection()
            thread = window.adapter_directory._thread
            self.assertIsNotNone(thread)
            self.assertTrue(thread.wait(5000))
            app.processEvents()
            self.assertEqual(scan.call_count, 1)

            window.switch_page(1)
            window.switch_page(2)
            window.switch_page(0)
            app.processEvents()
            self.assertEqual(scan.call_count, 1)
            window.close()

    def test_window_is_fixed_and_home_matches_the_shell(self):
        from PySide6.QtWidgets import QApplication
        from app.main_window import WINDOW_HEIGHT, WINDOW_WIDTH, MainWindow

        app = QApplication.instance() or QApplication([])
        window = MainWindow()
        window.show()
        app.processEvents()
        try:
            self.assertEqual(window.width(), WINDOW_WIDTH)
            self.assertEqual(window.height(), WINDOW_HEIGHT)
            self.assertEqual(window.minimumSize(), window.maximumSize())
            self.assertFalse(hasattr(window.title_bar, "max_btn"))
            self.assertEqual(window.title_bar.close_btn.objectName(), "winClose")
            self.assertEqual(window.title_bar.min_btn.objectName(), "winBtn")
            self.assertEqual(window.title_bar.close_btn.width(), 46)
            self.assertEqual(window.title_bar.close_btn.height(), 36)
            self.assertEqual(window.title_bar.min_btn.width(), 46)
            self.assertEqual(window.title_bar.min_btn.height(), 36)
            labels = [button.text() for button in window.sidebar._buttons.values()]
            self.assertEqual(labels, ["Home", "Settings", "About", "Help"])
            self.assertFalse(hasattr(window.dashboard_view, "settings_btn"))
            self.assertEqual(window.dashboard_view.host_btn.text(), "Sender")
            self.assertEqual(window.dashboard_view.client_btn.text(), "Receiver")
            self.assertEqual(window.dashboard_view.host_btn.height(), 40)
            self.assertFalse(window.dashboard_view.host_btn.icon().isNull())
            self.assertFalse(window.dashboard_view.client_btn.icon().isNull())
            window.sidebar.navigate.emit("settings")
            app.processEvents()
            self.assertEqual(window.stack.currentIndex(), 3)
            self.assertTrue(window.sidebar._buttons["settings"].isChecked())
            self.assertIn("#E81123", window.styleSheet())
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
