"""Checks whether this PC is ready for SkyDeck: ``python -m skydeck --check``."""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from collections.abc import Iterable
from pathlib import PureWindowsPath
from typing import Any

from skydeck.network import lan_addresses, port_is_free
from skydeck.standalone import FROZEN

log = logging.getLogger(__name__)

FIREWALL_KEY = (
    r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy\FirewallRules"
)

FACTS_SCRIPT = """
$p = Get-NetConnectionProfile -ErrorAction SilentlyContinue
$a = @($p | ForEach-Object {
  $i = Get-NetIPAddress -InterfaceIndex $_.InterfaceIndex -AddressFamily IPv4 `
       -ErrorAction SilentlyContinue
  @{ name = $_.InterfaceAlias; category = "$($_.NetworkCategory)"; ip = @($i.IPAddress)[0] } })
@{ networks = $a
   running = [bool](Get-Process -Name FlightSimulator -ErrorAction SilentlyContinue)
   store = [bool](Get-AppxPackage Microsoft.FlightSimulator)
} | ConvertTo-Json -Depth 4 -Compress
"""


REINSTALL = (
    "Download SkyDeck.exe again; an antivirus program may have damaged it."
    if FROZEN
    else "Delete .venv and run start.bat."
)


def firewall_command(ports: Iterable[int]) -> str:
    """Return the PowerShell command that lets other devices in the home network connect."""
    return (
        'New-NetFirewallRule -DisplayName "SkyDeck" -Direction Inbound -Protocol TCP '
        f"-LocalPort {','.join(map(str, ports))} -Profile Private -RemoteAddress LocalSubnet "
        "-Action Allow"
    )


def parse_rule(text: str) -> dict[str, list[str]]:
    """Split a firewall rule from the registry, ``v2.30|Action=Allow|Dir=In|...``."""
    rule: dict[str, list[str]] = {}
    for part in text.split("|"):
        key, separator, value = part.partition("=")
        if separator:
            rule.setdefault(key, []).append(value)
    return rule


def firewall_verdict(rules: Iterable[str], program: str, port: int, category: str) -> str:
    """Return ``allowed``, ``blocked`` or ``missing`` for incoming connections.

    Args:
        rules: Firewall rules as stored in the registry.
        program: Python executable that runs the server.
        port: SkyDeck's port.
        category: ``Public``, ``Private`` or ``Domain``.
    """
    verdict = "missing"
    for text in rules:
        rule = parse_rule(text)
        if rule.get("Active") != ["TRUE"] or rule.get("Dir") != ["In"]:
            continue
        if rule.get("Protocol", ["6"]) != ["6"] or category not in rule.get("Profile", [category]):
            continue
        app, ports = rule.get("App", [""])[0], rule.get("LPort")
        if app and PureWindowsPath(app) != PureWindowsPath(program):
            continue
        if ports and str(port) not in ports:
            continue
        if not app and not ports:
            continue  # Too general to be about SkyDeck, such as rules for services.
        if rule["Action"] == ["Block"]:
            return "blocked"  # Blocking rules win over allowing ones.
        verdict = "allowed"
    return verdict


def read_firewall_rules() -> list[str]:
    """Read the firewall rules, which needs no administrator rights."""
    import winreg

    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, FIREWALL_KEY) as key:
        return [str(winreg.EnumValue(key, i)[1]) for i in range(winreg.QueryInfoKey(key)[1])]


def _report(good: bool, text: str, fix: str = "") -> bool:
    print(f"  {'OK ' if good else '!! '} {text}")
    if fix and not good:
        print(f"      {fix}")
    return good


def read_facts() -> dict[str, Any]:
    """Ask Windows about its networks and MSFS. Takes a few seconds."""
    try:
        output = subprocess.run(
            ["powershell", "-NoProfile", "-Command", FACTS_SCRIPT],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        ).stdout
        return json.loads(output)
    except (OSError, subprocess.SubprocessError, ValueError):
        return {"networks": [], "running": False, "store": False}


def check_firewall(networks: list[dict[str, str]], ports: list[int]) -> list[tuple[str, str, str]]:
    """Return ``(network name, category, verdict)`` for every connected network.

    With several ports, the verdict is the first one that is not ``allowed``.
    """
    addresses = lan_addresses()
    # In a virtual environment python.exe only starts the real one, and the
    # firewall sees the real one.
    program = sys.executable if FROZEN else getattr(sys, "_base_executable", sys.executable)
    rules = read_firewall_rules()
    results = []
    for network in networks:
        if network["ip"] in addresses:
            category = network["category"].removesuffix("Authenticated")
            verdicts = [firewall_verdict(rules, program, port, category) for port in ports]
            verdict = next((v for v in verdicts if v != "allowed"), "allowed")
            results.append((network["name"], category, verdict))
    return results


def warn_about_firewall(ports: list[int]) -> None:
    """Log a warning if other devices will not be able to connect."""
    try:
        results = check_firewall(read_facts()["networks"], ports)
    except OSError:
        return  # Only advice; SkyDeck works without it.
    for name, category, verdict in results:
        if verdict != "allowed":
            log.warning(
                "Windows Firewall stops other devices on %s (%s network). Start SkyDeck with "
                "--check to see how to fix it",
                name,
                category,
            )


def run_checks(ports: list[int]) -> int:
    """Print the state of this PC.

    Args:
        ports: Ports that SkyDeck will use.

    Returns:
        0 when everything needed is fine, otherwise 1.
    """
    print("\nChecking this PC for SkyDeck\n")
    if sys.platform != "win32":
        _report(False, "SkyDeck needs Windows to read MSFS", "Only mock mode works here.")
        return 1

    try:
        from skydeck.sim.bridge import load_dll

        load_dll()
        good = _report(True, "SimConnect library loads")
    except (ImportError, OSError) as error:
        good = _report(False, f"SimConnect library: {error}", REINSTALL)

    facts = read_facts()
    if facts["running"]:
        _report(True, "MSFS is running")
    elif facts["store"]:
        _report(True, "MSFS is installed, not running now")
    else:
        print("  --  MSFS is not running. Start it to see live data.")

    for port in ports:
        free = port_is_free("0.0.0.0", port)
        _report(
            free,
            f"Port {port} is {'free' if free else 'in use'}",
            "SkyDeck may be running already.",
        )

    addresses = lan_addresses()
    good &= _report(
        bool(addresses),
        f"Network address: {', '.join(addresses) or 'none'}",
        "Connect to a network.",
    )

    closed = []
    for name, category, verdict in check_firewall(facts["networks"], ports):
        good &= _report(verdict == "allowed", f"Firewall on {name} ({category} network): {verdict}")
        if verdict != "allowed":
            closed.append(category)
    if closed:
        print("\n  Other devices cannot connect yet. Open PowerShell as administrator and run:\n")
        print(f"  {firewall_command(ports)}")
        if "Public" in closed:
            print(
                "\n  This works only in private networks. At home, set this network to Private in"
            )
            print("  the Windows settings under Network & internet. Leave it Public anywhere else.")
    print("\n  Ready to fly.\n" if good else "\n  Fix the lines marked !! and check again.\n")
    return 0 if good else 1
