# SkyDeck

![version](https://img.shields.io/badge/version-0.9.0-blue) ![license](https://img.shields.io/badge/license-MIT-green)

A co-pilot and live dashboard for Microsoft Flight Simulator 2020. SkyDeck runs on your gaming PC and shows
your flight on any phone, tablet or laptop on the same Wi-Fi. The viewing devices need only a browser.

> Screenshots: _to be added in v1.0.0_

## Features

Available now:

- Co-pilot that speaks: V1 and rotate, height callouts, top of descent, and warnings for gear, speed, bank,
  sink rate, stall, fuel and parking brake
- Advice for every phase of flight, with descent rate and fuel on arrival
- Remote controls for gear, flaps, lights, parking brake, autopilot and pause, protected by a PIN
- Checklists for Airbus, Boeing, Cessna 172, fighters and any other aircraft. They follow the flight, tick what the
  simulator shows as done and read the next item aloud
- SimBrief import, automatic when you generate a new plan, or a plan entered by hand
- Weather briefing in plain language for departure, destination and alternate, also read aloud before the descent
- Live map with your route, trail and destination
- Landing analyzer with score, and an automatic logbook with records, a filter per virtual airline
  and CSV export
- Every flight is recorded: replay it on the map and the flight display, or export it to Google Earth (KML) and GPX
- Approach check that shows whether the final approach was stable
- Roster with a roster maker, for virtual airlines and personal flights. Landings tick flights off by themselves
- Live flight display: airspeed, altitude, vertical speed, heading, attitude, Mach, autopilot modes
- Fuel, wind with headwind and crosswind, gear, flaps, parking brake, G-force, temperature, sim clocks
- Choice of units: kg or lb, NM or km, °C or °F, hPa or inHg
- Runs from a single `SkyDeck.exe` without Python
- Optional HTTPS: install SkyDeck as an app that opens offline and keeps the screen on
- Reconnects by itself when MSFS starts, stops or crashes
- Mock mode: a complete simulated flight, no MSFS needed
- Reachable only from your local network

See what comes next in the [roadmap](ROADMAP.md).

## Quick start

**With `SkyDeck.exe`:** double-click it. Your browser opens the dashboard.

**From this folder:**

1. Install [Python 3.11+](https://www.python.org/downloads/) and tick **Add python.exe to PATH**
2. Double-click `start.bat`. The first start takes a few minutes
3. Your browser opens the dashboard. Start MSFS whenever you like
4. Tap **Voice off** to turn the co-pilot's voice on

The .exe is not in this folder; [build it](docs/DEVELOPMENT.md#build-the-exe) with one command. To try SkyDeck without MSFS, run `.\start.bat --mock` in PowerShell. To check your PC, run `.\start.bat --check`.
The [setup guide](docs/SETUP.md) explains each step.

## Connect a phone

Put the phone on the same Wi-Fi as the PC and scan the QR code that SkyDeck prints when it starts, also shown
under **Settings**. If the
page does not load, Windows Firewall is the usual cause: see [the firewall step](docs/SETUP.md#6-allow-skydeck-through-windows-firewall).

To install SkyDeck as an app on the phone, see [the HTTPS step](docs/SETUP.md#8-install-it-as-an-app).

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

[MIT](LICENSE). `SkyDeck.exe` also contains the SimConnect package, which has the AGPL-3.0 license. If you pass the .exe on,
offer the source code with it. `SkyDeck.exe --licenses` prints all licenses. The bundled Mona Sans font has its own [license](skydeck/web/fonts/LICENSE-MonaSans.txt), as
has [Leaflet](skydeck/web/vendor/leaflet/LICENSE). Airport data comes from [OurAirports](https://ourairports.com/data/)
(public domain), map tiles from [OpenStreetMap](https://www.openstreetmap.org/copyright),
weather from [aviationweather.gov](https://aviationweather.gov/). Flight plans come from your own
[SimBrief](https://www.simbrief.com/) account.
SkyDeck is not affiliated with Microsoft, Asobo Studio, Navigraph or any airline. Do not use it for real-world flying.
