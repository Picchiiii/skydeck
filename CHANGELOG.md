# Changelog

This file follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-12-25

### Added

- Co-pilot strip with the flight phase and advice for the current situation.
- Spoken and on-screen alerts: V1, rotate, heights from 1,000 to 10 ft, top of descent, gear, speed below
  10,000 ft, overspeed, stall, bank, sink rate, fuel and parking brake. Each can be switched off.
- Live map with trail, destination search and follow mode.
- Trip figures: distance, time to go, descent path, fuel burn, fuel on arrival and endurance.
- Flight phase detection, landing analyzer with score, and an automatic logbook with chart and CSV export.
- Settings page: takeoff speeds per aircraft, reserve fuel, bank limit, alerts and a QR code.
- `start.bat`, which installs and starts SkyDeck.
- `--check`, which examines the PC, and a start-up warning when the firewall blocks other devices.

### Changed

- SkyDeck runs at a lower process priority than MSFS.
- The simulated flight descends by the 3:1 rule and reports its speed as the sim rate.

## [0.1.0] - 2026-12-25

### Added

- Live dashboard with a flight display, autopilot modes, fuel, wind, configuration and simulator clocks.
- SimConnect bridge that reads all variables in one request and reconnects automatically.
- Aircraft profiles that can replace individual variables, with a profile for the FlyByWire A32NX.
- Mock mode with a full Zurich to Geneva flight, adjustable speed, selectable starting point and
  simulated connection loss.
- WebSocket stream and REST endpoints for version, status and telemetry.
- Start-up banner with the LAN address and a QR code.
- Web app manifest and icons for adding SkyDeck to a home screen.
- Tests, linting and project documentation.

### Security

- Requests are accepted only from private addresses, and only for this PC's own address or name, so
  websites cannot reach SkyDeck through the browser.
