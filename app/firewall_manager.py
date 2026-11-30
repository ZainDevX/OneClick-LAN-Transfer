"""
Windows Defender Firewall Management for OneClick LAN Transfer.
Configures and removes strictly necessary firewall rules for direct LAN file transfer.
"""

import subprocess
import logging
from typing import Optional, List
from .permissions import is_admin, run_elevated_command, get_hidden_subprocess_kwargs

logger = logging.getLogger("OneClickLAN.Firewall")

RULE_NAME = "OneClickLAN_Direct_Transfer"

def _show_rule_output(rule_name: str = RULE_NAME) -> tuple[bool, str]:
    """Return (exists, stdout) for a named rule in Windows Firewall without flashing console windows."""
    cmd = f'netsh advfirewall firewall show rule name="{rule_name}"'
    try:
        res = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            check=False,
            **get_hidden_subprocess_kwargs()
        )
        stdout = res.stdout or ""
        exists = res.returncode == 0 and "No rules match" not in stdout
        return exists, stdout
    except Exception as e:
        logger.warning(f"Failed to check firewall rule status: {e}")
        return False, ""


def rule_exists(rule_name: str = RULE_NAME) -> bool:
    """Check if the firewall rule already exists in Windows Firewall without flashing console windows."""
    exists, _ = _show_rule_output(rule_name)
    return exists


def firewall_rule_matches(
    port: int = 52428,
    rule_name: str = RULE_NAME,
    local_ip: Optional[str] = None,
) -> bool:
    """
    True when the existing firewall rule is enabled, allows the target TCP port,
    covers Public + Private profiles (required because gateway-less Cat6 links
    are classified as 'Unidentified network' / Public by Windows NLA), and
    matches local_ip when specified.
    """
    exists, stdout = _show_rule_output(rule_name)
    if not exists:
        return False
    lowered = stdout.lower()
    if f"{port}" not in lowered:
        return False
    if "public" not in lowered or "private" not in lowered:
        return False
    if local_ip and local_ip.lower() not in lowered:
        return False
    return True


def firewall_add_command(
    port: int = 52428,
    rule_name: str = RULE_NAME,
    local_ip: Optional[str] = None,
) -> str:
    """
    netsh command allowing inbound TCP on the transfer port scoped strictly to the
    direct LAN subnet across all profiles (so Windows 'Unidentified network' Public
    classification on gateway-less Cat6 cables never blocks peer connections, while
    Wi-Fi / non-subnet interfaces remain unexposed).
    """
    local_ip_arg = f"localip={local_ip} " if local_ip else ""
    return (
        f'netsh advfirewall firewall add rule '
        f'name="{rule_name}" '
        f'dir=in '
        f'action=allow '
        f'protocol=TCP '
        f'{local_ip_arg}'
        f'remoteip=localsubnet '
        f'localport={port} '
        f'profile=any '
        f'description="Allow inbound high-speed direct Ethernet file transfers for OneClick LAN Transfer."'
    )


def firewall_delete_command(rule_name: str = RULE_NAME) -> str:
    """netsh command that removes only this application's firewall rule."""
    return f'netsh advfirewall firewall delete rule name="{rule_name}"'


def add_firewall_rule(
    port: int = 52428,
    rule_name: str = RULE_NAME,
    local_ip: Optional[str] = None,
) -> tuple[bool, str]:
    """
    Add or update an inbound firewall rule allowing TCP traffic on the application port
    for the direct local subnet.
    """
    if firewall_rule_matches(port=port, rule_name=rule_name, local_ip=local_ip):
        logger.info(f"Firewall rule '{rule_name}' already active and up to date.")
        return True, "Firewall rule already active."

    from .permissions import PrivilegedCommand, run_privileged_commands

    commands = []
    if rule_exists(rule_name):
        commands.append(PrivilegedCommand(firewall_delete_command(rule_name), False, "Clean old firewall"))
    cmd = firewall_add_command(port=port, rule_name=rule_name, local_ip=local_ip)
    commands.append(PrivilegedCommand(cmd, True, "Firewall rule"))

    logger.info(f"Configuring firewall rule: {cmd}")
    batch = run_privileged_commands(commands)
    if batch.cancelled:
        return False, "Administrator permission was cancelled."
    if batch.launch_error:
        return False, batch.launch_error
    fw_res = next((r for r in batch.results if r.label == "Firewall rule"), None)
    if fw_res and fw_res.ok:
        logger.info(f"Successfully configured firewall rule '{rule_name}' for port {port}")
        return True, "Firewall rule configured successfully."
    output = ((fw_res.stdout or fw_res.stderr).strip() if fw_res else "Command failed.")
    logger.error(f"Failed to add firewall rule: {output}")
    return False, output

def remove_firewall_rule(rule_name: str = RULE_NAME) -> tuple[bool, str]:
    """
    Safely delete ONLY the firewall rule created by OneClick LAN Transfer.
    """
    if not rule_exists(rule_name):
        logger.info(f"Firewall rule '{rule_name}' does not exist, nothing to clean up.")
        return True, "Rule not present."

    cmd = firewall_delete_command(rule_name)
    logger.info(f"Removing firewall rule: {cmd}")
    success, output = run_elevated_command(cmd)
    if success:
        logger.info(f"Successfully deleted firewall rule '{rule_name}'")
        return True, "Firewall rule removed successfully."
    else:
        logger.error(f"Failed to remove firewall rule: {output}")
        return False, output
