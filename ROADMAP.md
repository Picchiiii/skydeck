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
- **0.9.0** Single `SkyDeck.exe` that needs no Python
- **1.0.0** Documentation review and screenshots
- **1.1.0** Guided test in the simulator, with a report
- **1.2.0** Voice commands with spoken answers, offline
- **1.3.0** Landing runways, radios and transponder, fighter panel, cabin announcements
- **1.4.0** Pilot career, landing trends, flight picture, backups
- **1.5.0** Android app, watching from away through Tailscale
- **1.6.0** QR code that is new every time and connects one device until SkyDeck closes
- **1.7.0** Updates in the app: check at start, download, checksum, restart into the new version
- **1.8.0** Daily update check that waits for the end of a flight, download progress in the app, clean-up of old downloads, optional code signing

## Next

The first thing after 1.0.0 is to confirm SkyDeck in the simulator, following the
[checks in the simulator](docs/DEVELOPMENT.md#checks-in-the-simulator). The guided test
collects the results. What they find is fixed in the next version.

## Open questions

- Confirm the Fenix A320 variable names in the simulator, then add its overrides.
- Check which standard variables other add-on airliners and fighters leave empty.
- Check the limits of the approach check with real landings, add-ons above all.
- Compare the automatic checklist ticks with the real aircraft state in the simulator, add-ons above all.
- Test the control events in the simulator, with default aircraft, A32NX and Fenix.
- Start the .exe on a PC where Python was never installed.
- Decide on the license of a public .exe: the SimConnect package inside it is AGPL-3.0.
- Install an update of the Android app on a real phone, from the dialog to Install.
- Choose a code-signing certificate for SkyDeck.exe.
- Test the Android app on a real phone, and watching from away over a real Tailscale network.
- Test the certificate setup and the installed app on a real iPhone and Android phone.
- Compare the estimated landing distance with real landings.
- Test the voice commands with a real voice, and with an Indian accent above all.

## Ideas

- Documentation website built with MkDocs
- Support for MSFS 2024
