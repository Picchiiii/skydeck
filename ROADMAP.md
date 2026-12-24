# Roadmap

## Done

- **0.1.0** Project setup, SimConnect bridge, mock mode, WebSocket, basic dashboard
- **0.2.0** Co-pilot: live map, flight phases, logbook, landing analyzer, alerts and voice callouts, fuel
  monitor, settings page, `start.bat`
- **0.3.0** Flight planning: SimBrief import, plans by hand, route on the map, METAR and TAF in plain language,
  airline and flight number in the logbook
- **0.4.0** Checklists that follow the flight, with automatic ticks, voice and own files
- **0.5.0** Remote controls with PIN
- **0.6.0** New design for every page

## Planned

| Version | Content |
| --- | --- |
| 0.7.0 | Recording, replay, KML and GPX export |
| 0.8.0 | Choice of units, V-speeds in aircraft profiles, optional HTTPS with full PWA support |
| 0.9.0 | Single .exe built with PyInstaller |
| 1.0.0 | Documentation review, screenshots, release |

## Open questions

- Confirm the Fenix A320 variable names in the simulator, then add its overrides.
- Check which standard variables other add-on airliners and fighters leave empty.
- Find out which flight tracking system IndiGo Virtual and Air India Virtual use, and whether it offers an interface
  for sending reports directly.
- Compare the automatic checklist ticks with the real aircraft state in the simulator, add-ons above all.
- Test the control events in the simulator, with default aircraft, A32NX and Fenix.

## Ideas

- Documentation website built with MkDocs
- Support for MSFS 2024
