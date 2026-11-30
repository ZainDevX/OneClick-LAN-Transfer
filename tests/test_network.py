"""
Unit tests for network adapter detection, backup persistence, and conflict detection.
"""

import unittest
import tempfile
import shutil
import json
from pathlib import Path

from app.adapter_detection import (
    AdapterInfo,
    AdapterConfig,
    prefix_to_netmask,
    get_physical_ethernet_adapters,
    get_all_adapters
)
from app.network_manager import NetworkManager

class TestNetwork(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.net_mgr = NetworkManager(backup_dir=self.temp_dir)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_prefix_to_netmask(self):
        self.assertEqual(prefix_to_netmask(24), "255.255.255.0")
        self.assertEqual(prefix_to_netmask(16), "255.255.0.0")
        self.assertEqual(prefix_to_netmask(8), "255.0.0.0")

    def test_adapter_detection_runnable(self):
        """Verify get_all_adapters executes without exceptions on Windows."""
        adapters = get_all_adapters()
        self.assertIsInstance(adapters, list)
        for a in adapters:
            self.assertIsInstance(a.name, str)
            self.assertIsInstance(a.is_physical_ethernet, bool)
            self.assertIsInstance(a.is_wifi, bool)
            self.assertIsInstance(a.is_virtual, bool)

    def test_backup_and_restore_file_creation(self):
        """Verify network backup file is properly structured."""
        dummy_adapter = AdapterInfo(
            name="MockEthernet",
            interface_description="Mock Controller",
            interface_index=999,
            mac_address="00-11-22-33-44-55",
            status="Up",
            link_speed="1 Gbps",
            physical_media_type="802.3",
            is_connected=True,
            is_physical_ethernet=True,
            is_wifi=False,
            is_virtual=False,
            config=AdapterConfig(
                dhcp_enabled=True,
                ipv4_address="192.168.1.100",
                subnet_mask="255.255.255.0",
                prefix_length=24,
                default_gateway="192.168.1.1",
                dns_servers=["1.1.1.1", "8.8.8.8"]
            )
        )

        backup_file = self.net_mgr.save_original_config(dummy_adapter)
        self.assertTrue(backup_file.exists())

        with open(backup_file, "r") as f:
            data = json.load(f)

        self.assertEqual(data["adapter_name"], "MockEthernet")
        self.assertTrue(data["dhcp_enabled"])
        self.assertEqual(data["default_gateway"], "192.168.1.1")
        self.assertEqual(len(data["dns_servers"]), 2)

    def test_backup_retains_original_dhcp_config_across_repeated_runs(self):
        """Regression test: second configure call must not overwrite original DHCP backup with 192.168.50.1."""
        from unittest.mock import patch

        dhcp_adapter = AdapterInfo(
            name="MockEthernet",
            interface_description="Mock Controller",
            interface_index=999,
            mac_address="00-11-22-33-44-55",
            status="Up",
            link_speed="1 Gbps",
            physical_media_type="802.3",
            is_connected=True,
            is_physical_ethernet=True,
            is_wifi=False,
            is_virtual=False,
            config=AdapterConfig(dhcp_enabled=True, ipv4_address=None),
        )
        with patch("app.network_manager.get_adapter_ip_config", return_value=AdapterConfig(dhcp_enabled=True, ipv4_address=None)):
            backup_file = self.net_mgr.save_original_config(dhcp_adapter)

        static_adapter = AdapterInfo(
            name="MockEthernet",
            interface_description="Mock Controller",
            interface_index=999,
            mac_address="00-11-22-33-44-55",
            status="Up",
            link_speed="1 Gbps",
            physical_media_type="802.3",
            is_connected=True,
            is_physical_ethernet=True,
            is_wifi=False,
            is_virtual=False,
            config=AdapterConfig(dhcp_enabled=False, ipv4_address="192.168.50.1", subnet_mask="255.255.255.0"),
        )
        with patch("app.network_manager.get_adapter_ip_config") as query_again:
            self.net_mgr.save_original_config(static_adapter)
            query_again.assert_not_called()

        saved = json.loads(backup_file.read_text(encoding="utf-8"))
        self.assertTrue(saved["dhcp_enabled"])
        self.assertIsNone(saved["ipv4_address"])

    def test_skips_netsh_reset_when_static_ip_already_usable(self):
        """Regression test: already-Preferred 192.168.50.1 must not re-run 'netsh set address'."""
        from unittest.mock import patch
        from app.permissions import BatchResult, CommandResult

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
            config=AdapterConfig(dhcp_enabled=False, ipv4_address="192.168.50.1", subnet_mask="255.255.255.0"),
        )

        captured_commands = []

        def fake_run(cmds):
            captured_commands.extend(cmds)
            return BatchResult(results=[
                CommandResult(label=c.label, command=c.command, returncode=0, stdout="Ok.", stderr="", ok=True, required=c.required)
                for c in cmds
            ])

        with patch("app.network_manager.get_adapter_ip_config", return_value=adapter.config), \
                patch("app.network_manager.find_subnet_conflict", return_value=None), \
                patch("app.network_manager.adapter_has_usable_ipv4", return_value=True), \
                patch("app.network_manager.firewall_rule_matches", return_value=False), \
                patch("app.network_manager.rule_exists", return_value=False), \
                patch("app.network_manager.run_privileged_commands", side_effect=fake_run), \
                patch("app.network_manager.wait_for_ipv4", return_value=(True, ["192.168.50.1"])):
            res = self.net_mgr.configure_host_network(adapter)

        self.assertTrue(res.ip_verified)
        self.assertTrue(res.firewall_ok)
        labels = [c.label for c in captured_commands]
        self.assertNotIn("Set static IP", labels)
        self.assertIn("Firewall rule", labels)

if __name__ == "__main__":
    unittest.main()
