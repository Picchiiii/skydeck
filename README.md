# SkyDeck

![version](https://img.shields.io/badge/version-1.8.0-blue) ![license](https://img.shields.io/badge/license-MIT-green)

A co-pilot and live dashboard for Microsoft Flight Simulator 2020. SkyDeck runs on your gaming PC and shows
your flight on your phone, tablet or laptop on the same Wi-Fi. The viewing devices need only a browser.

![Flight view on a laptop: flight display, trip, fuel and wind](docs/images/flight-laptop.webp)

| Controls | Checklist | Map | Landing result |
| --- | --- | --- | --- |
| ![Controls for gear, flaps and autopilot](docs/images/controls-phone.webp) | ![Checklist before the approach](docs/images/checklist-phone.webp) | ![Map with the planned route](docs/images/map-phone.webp) | ![Landing with a score of 81](docs/images/landing-phone.webp) |

> **Status:** everything was tested with a simulated flight. It has not been confirmed inside MSFS yet, above all the remote controls and
> add-on aircraft. See [aircraft support](docs/USER_GUIDE.md#aircraft-support).

## Features

**In flight**

- Live flight display with speed, altitude, heading, attitude and autopilot modes, plus fuel, wind and aircraft systems
- Co-pilot that speaks: V1 and rotate, height callouts, top of descent, and warnings for gear, speed, bank, sink rate, stall,
  fuel and parking brake
- Voice commands: say "gear up" or "landing checklist, please", and the co-pilot does it and answers. Recognised on your PC, offline
- Advice for every phase of flight, with descent rate and fuel on arrival
- Remote controls for gear, flaps, lights, parking brake, autopilot, radios, transponder and pause, protected by a PIN
- Checklists for Airbus, Boeing, Cessna 172, fighters and any other aircraft. They follow the flight and tick what the
  simulator shows as done
- Fighter panel with G-force, angle of attack and afterburner, and a call at bingo fuel
- Cabin announcements on virtual airline flights
- Live map with route, trail and destination

**Before and after**

- SimBrief import, automatic when you generate a new plan, or a plan entered by hand
- Weather briefing in plain language for departure, destination and alternate
- Career with rank, streaks and 16 achievements, for each virtual airline and for personal flights
- Landing trends by aircraft and airport, and a picture of every flight to share
- Daily backups on the PC, and one file to save and restore everything
- Best landing runway for the wind, with the estimated distance your aircraft needs
- Roster with a roster maker, for virtual airlines and personal flights
- Automatic logbook with landing scores, records, routes and CSV export
- Replay of every flight, a check of the final approach, and export to Google Earth (KML) and GPX

**Practical**

- Runs from a single `SkyDeck.exe`, or from source with Python
- One device at a time: scan the QR code on your PC. It is new every time, and closing SkyDeck ends the connection
- Android app that keeps logbook and replays on the phone, for when the PC is off
- Watch from anywhere through your own [Tailscale](docs/SETUP.md#10-watch-from-anywhere-optional) network, if you turn it on. The controls stay at home
- Otherwise reachable only from your local network, with optional HTTPS to install it as an app on phones
- Units in kg or lb, NM or km, °C or °F, hPa or inHg
- Guided test that finds out what works in your aircraft and writes a report
- Reconnects by itself when MSFS starts, stops or crashes
- Says when a new version is out, downloads it on request and checks it, on the PC and in the Android app
- Mock mode: a complete simulated flight, no MSFS needed

## Quick start

**With `SkyDeck.exe`:** download it from the [latest release](https://github.com/Picchiiii/skydeck/releases/latest) and double-click it. Your browser opens the
dashboard. Windows may warn about an unknown publisher; click **More info > Run anyway**. You can also
[build it yourself](docs/DEVELOPMENT.md#build-the-exe).

**From source:**

1. Install [Python 3.11+](https://www.python.org/downloads/) and tick **Add python.exe to PATH**
2. Double-click `start.bat`. The first start takes a few minutes

Then start MSFS whenever you like, and tap **Voice off** to turn the co-pilot's voice on.

To try SkyDeck without MSFS, run `.\start.bat --mock` in PowerShell. To check your PC, run `.\start.bat --check`.
The [setup guide](docs/SETUP.md) explains each step.

## Connect a phone

Put the phone on the same Wi-Fi as the PC and scan the QR code that SkyDeck shows when it starts. Each code works once and
connects one device, until you close SkyDeck. **Connect phone** shows a new one.
If the page does not load, Windows Firewall is the usual cause: see [the firewall step](docs/SETUP.md#6-allow-skydeck-through-windows-firewall).

To install SkyDeck as an app, see [the app step](docs/SETUP.md#8-install-it-as-an-app).

## Documentation

| For users | For developers |
| --- | --- |
| [Setup](docs/SETUP.md) | [Development](docs/DEVELOPMENT.md) |
| [User guide](docs/USER_GUIDE.md) | [Architecture](docs/ARCHITECTURE.md) |
| [Configuration](docs/CONFIGURATION.md) | [API](docs/API.md) |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | [SimVars](docs/SIMVARS.md) |
| [FAQ](docs/FAQ.md) | [Contributing](CONTRIBUTING.md) |
| [Changelog](CHANGELOG.md) | [Decision records](docs/adr/README.md) |
| [Roadmap](ROADMAP.md) | [Release checklist](RELEASE_CHECKLIST.md) |

## License

[MIT](LICENSE). `SkyDeck.exe` also contains the SimConnect package, which has the AGPL-3.0 license. If you pass the .exe on,
offer the source code with it. `SkyDeck.exe --licenses` prints all licenses. The bundled Mona Sans font has its own [license](skydeck/web/fonts/LICENSE-MonaSans.txt), as
has [Leaflet](skydeck/web/vendor/leaflet/LICENSE). Airport data comes from [OurAirports](https://ourairports.com/data/)
(public domain), map tiles from [OpenStreetMap](https://www.openstreetmap.org/copyright),
weather from [aviationweather.gov](https://aviationweather.gov/). Flight plans come from your own
[SimBrief](https://www.simbrief.com/) account.
SkyDeck is not affiliated with Microsoft, Asobo Studio, Navigraph or any airline. Do not use it for real-world flying.
