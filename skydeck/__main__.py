"""Command line entry point: ``python -m skydeck``."""

from __future__ import annotations

import argparse
import ctypes
import logging
import sys
import threading
import webbrowser
from pathlib import Path

import qrcode

from skydeck import __version__, certificates
from skydeck.app import SourceFactory, create_app
from skydeck.doctor import run_checks, warn_about_firewall
from skydeck.network import is_local_address, lan_addresses, port_is_free
from skydeck.pairing import Pairing, pair_link
from skydeck.server import serve
from skydeck.sim.mock import MOCK_STARTS, MockSource
from skydeck.sim.simvars import load_events, load_profiles, load_simvars
from skydeck.standalone import FROZEN, print_licenses, run
from skydeck.storage import data_dir
from skydeck.update import UPDATE_URL

log = logging.getLogger("skydeck")

DEFAULT_PORT = 8420
DEFAULT_HTTPS_PORT = 8443


def positive(text: str) -> float:
    """Parse a number above zero for argparse."""
    value = float(text)
    if not 0 < value < float("inf"):
        raise argparse.ArgumentTypeError("must be greater than 0")
    return value


def private_ip(text: str) -> str:
    """Parse a private IP address for argparse."""
    if not is_local_address(text):
        raise argparse.ArgumentTypeError("must be a private IP address")
    return text


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse the command line."""
    parser = argparse.ArgumentParser(
        prog="skydeck", description="Flight dashboard for MSFS 2020 on your local network."
    )
    parser.add_argument("--version", action="version", version=f"SkyDeck {__version__}")
    parser.add_argument("--host", default="0.0.0.0", help="address to listen on (%(default)s)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="port (%(default)s)")
    parser.add_argument(
        "--https", action="store_true", help="also serve HTTPS, for installing the app on phones"
    )
    parser.add_argument(
        "--https-port", type=int, default=DEFAULT_HTTPS_PORT, help="port for HTTPS (%(default)s)"
    )
    parser.add_argument(
        "--lan-ip", type=private_ip, help="address for the QR code, if the wrong one is picked"
    )
    parser.add_argument("--no-qr", action="store_true", help="do not print the QR code")
    parser.add_argument(
        "--open",
        action=argparse.BooleanOptionalAction,
        default=FROZEN,  # Whoever double-clicks the .exe expects to see something.
        help="open the page in a browser",
    )
    parser.add_argument(
        "--licenses", action="store_true", help="print the licenses of bundled software and exit"
    )
    parser.add_argument(
        "--check", action="store_true", help="check this PC for common problems and exit"
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=data_dir(),
        help="folder for logbook and own checklists (%(default)s)",
    )
    parser.add_argument(
        "--log-level", default="info", choices=["debug", "info", "warning", "error"]
    )
    parser.add_argument(
        "--update-url",
        default=UPDATE_URL,
        metavar="URL",
        help="where to look for new versions; 'off' never looks (%(default)s)",
    )
    mock = parser.add_argument_group("mock mode")
    mock.add_argument("--mock", action="store_true", help="simulate a flight; no MSFS needed")
    mock.add_argument("--mock-speed", type=positive, default=1.0, help="time multiplier (1)")
    mock.add_argument(
        "--mock-start", choices=MOCK_STARTS, default="parked", help="where the flight begins"
    )
    mock.add_argument(
        "--mock-drop",
        type=positive,
        default=0.0,
        metavar="SECONDS",
        help="lose the simulated connection this often, to test reconnecting",
    )
    args = parser.parse_args(argv)
    if args.https and args.https_port == args.port:
        parser.error("--https-port must differ from --port")
    return args


def source_factory(args: argparse.Namespace) -> SourceFactory:
    """Choose the data source for the given options."""
    if args.mock:
        return lambda on_sample, on_status: MockSource(
            on_sample, on_status, args.mock_speed, args.mock_start, args.mock_drop
        )
    # Imported here because it needs Windows.
    from skydeck.sim.bridge import SimConnectSource

    simvars = load_simvars()
    profiles = load_profiles(simvars)
    events = load_events()
    return lambda on_sample, on_status: SimConnectSource(
        on_sample, on_status, simvars, profiles, events
    )


def print_banner(
    args: argparse.Namespace, pairing: Pairing, certificate: Path | None = None
) -> None:
    """Print the addresses to open and a QR code for the first one.

    Args:
        args: Command line options.
        pairing: Holds the code that connects a device.
        certificate: Certificate for devices, when HTTPS is on.
    """
    addresses = [args.lan_ip] if args.lan_ip else lan_addresses()
    print(f"\nSkyDeck {__version__}{' (mock flight)' if args.mock else ''}\n")
    print(f"  On this PC:       http://localhost:{args.port}")
    if args.host == "127.0.0.1":
        print("\n  Other devices cannot connect while --host is 127.0.0.1.\n")
        return
    if not addresses:
        print("\n  No local network found. Connect this PC to Wi-Fi or Ethernet.\n")
        return
    print(f"  On other devices: http://{addresses[0]}:{args.port}")
    for address in addresses[1:]:
        print(f"  If that fails:    http://{address}:{args.port}")
    if certificate:
        print(f"  Over HTTPS:       https://{addresses[0]}:{args.https_port}")
        print("                    Set up each device first: open Settings, This device.")
        # The certificate reaches the phone over plain HTTP; this lets careful users verify it.
        print(f"  Certificate:      SHA-256 {certificates.fingerprint(certificate)}")
    print(f"  Code:             {pairing.shown_key} (works once; this PC's page shows new ones)")
    if not args.no_qr:
        print("\n  Scan with your phone (same Wi-Fi):\n")
        code = qrcode.QRCode(border=2)
        code.add_data(pair_link(f"http://{addresses[0]}:{args.port}", pairing.key))
        code.print_ascii(invert=True)
    print("  Press Ctrl+C to stop.\n", flush=True)


def yield_to_games() -> None:
    """Lower this process's priority so MSFS always gets the CPU first."""
    if sys.platform == "win32":
        below_normal = 0x4000
        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), below_normal)


def main(argv: list[str] | None = None) -> int:
    """Run SkyDeck.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    # The QR code needs block characters that older Windows code pages lack.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(
        level=args.log_level.upper(), format="%(asctime)s %(levelname)-7s %(name)s: %(message)s"
    )
    ports = [args.port, args.https_port] if args.https else [args.port]
    if args.licenses:
        return print_licenses()
    if args.check:
        return run_checks(ports)
    if not args.mock and sys.platform != "win32":
        print("SkyDeck reads MSFS through SimConnect, which needs Windows. Try --mock.")
        return 1
    for port, option in zip(ports, ("--port", "--https-port"), strict=False):
        if not port_is_free(args.host, port):
            print(f"Port {port} is in use. Is SkyDeck already running? Try {option} {port + 1}.")
            return 1

    log.info("SkyDeck %s starting", __version__)
    yield_to_games()
    # Simulated flights stay out of the real logbook.
    database = args.data_dir / ("skydeck-mock.sqlite3" if args.mock else "skydeck.sqlite3")
    certificate = secure = None
    if args.https:
        folder = args.data_dir / "https"
        addresses = [*([args.lan_ip] if args.lan_ip else []), *lan_addresses()]
        certificate = certificates.prepare(folder, addresses)
        secure = (args.https_port, certificates.server_context(folder))
    app = create_app(
        source_factory(args),
        mock=args.mock,
        database=database,
        port=args.port,
        lan_ip=args.lan_ip,
        own_checklists=args.data_dir / "checklists",
        https_port=args.https_port if args.https else None,
        certificate=certificate,
        backups=None if args.mock else args.data_dir / "backups",
        update_url=None if args.update_url == "off" else args.update_url,
        update_folder=args.data_dir / "updates",
        exe=Path(sys.executable) if FROZEN else None,
    )
    print_banner(args, app.state.pairing, certificate)
    if sys.platform == "win32" and args.host != "127.0.0.1":
        threading.Thread(target=warn_about_firewall, args=[ports], daemon=True).start()
    if args.open:
        # Shortly after start-up, when the server is listening.
        threading.Timer(1.5, webbrowser.open, [f"http://localhost:{args.port}"]).start()
    serve(app, args.host, args.port, secure)
    return 0


if __name__ == "__main__":
    sys.exit(run(main))
