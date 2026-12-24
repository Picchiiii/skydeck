# Changelog

This file follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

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
