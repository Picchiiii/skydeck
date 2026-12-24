# SkyDeck

![version](https://img.shields.io/badge/version-0.1.0-blue) ![license](https://img.shields.io/badge/license-MIT-green)

A live flight dashboard for Microsoft Flight Simulator 2020. SkyDeck runs on your gaming PC and shows
your flight on any phone, tablet or laptop on the same Wi-Fi. The viewing devices need only a browser.

> Screenshots: _to be added in v1.0.0_

## Features

Available now:

- Live flight display: airspeed, altitude, vertical speed, heading, attitude, Mach, autopilot modes
- Fuel, wind with headwind and crosswind, gear, flaps, parking brake, G-force, temperature, sim clocks
- Reconnects by itself when MSFS starts, stops or crashes
- Mock mode: a complete simulated flight, no MSFS needed
- Works only on your local network

Planned: live map, logbook, landing analyzer, voice callouts, SimBrief and weather briefing, checklists,
fuel predictions, remote controls and flight replay. See the [roadmap](ROADMAP.md).

## Quick start

You need Windows 10 or 11 and [Python 3.11+](https://www.python.org/downloads/). In PowerShell, in this folder:

1. `py -m venv .venv`
2. `.\.venv\Scripts\python -m pip install -e .`
3. `.\.venv\Scripts\python -m skydeck --mock` to try it with a simulated flight
4. Open <http://localhost:8420>
5. To use it with MSFS, run step 3 without `--mock`

New to Python? Follow the [setup guide](docs/SETUP.md) instead.

## Connect a phone

Put the phone on the same Wi-Fi as the PC and scan the QR code that SkyDeck prints when it starts. If the
page does not load, Windows Firewall is the usual cause: see [the firewall step](docs/SETUP.md#6-allow-skydeck-through-windows-firewall).

## Documentation

| For users | For developers |
| --- | --- |
| [Setup](docs/SETUP.md) | [Development](docs/DEVELOPMENT.md) |
| [User guide](docs/USER_GUIDE.md) | [Architecture](docs/ARCHITECTURE.md) |
| [Configuration](docs/CONFIGURATION.md) | [API](docs/API.md) |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | [SimVars](docs/SIMVARS.md) |
| [FAQ](docs/FAQ.md) | [Contributing](CONTRIBUTING.md) |
| [Changelog](CHANGELOG.md) | [Decision records](docs/adr/README.md) |

## License

[MIT](LICENSE). The bundled B612 font has its own [license](skydeck/web/fonts/LICENSE-B612.txt).
SkyDeck is not affiliated with Microsoft or Asobo Studio. Do not use it for real-world flying.
