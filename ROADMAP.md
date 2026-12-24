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
- **0.7.0** Recording, replay, KML and GPX export, approach check, roster, virtual airlines, records and route map
- **0.8.0** Choice of units, typical takeoff speeds in aircraft profiles, optional HTTPS with an installable app

## Planned

| Version | Content |
| --- | --- |
| 0.9.0 | Single .exe built with PyInstaller |
| 1.0.0 | Documentation review, screenshots, release |

## Open questions

- Confirm the Fenix A320 variable names in the simulator, then add its overrides.
- Check which standard variables other add-on airliners and fighters leave empty.
- Check the limits of the approach check with real landings, add-ons above all.
- Compare the automatic checklist ticks with the real aircraft state in the simulator, add-ons above all.
- Test the control events in the simulator, with default aircraft, A32NX and Fenix.
- Test the certificate setup and the installed app on a real iPhone and Android phone.

## Ideas

- Documentation website built with MkDocs
- Support for MSFS 2024
