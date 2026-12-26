# Changelog

This file follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.8.0] - 2026-12-26

### Added

- SkyDeck also looks for a new version once a day while it stays open. During a flight the offer waits until you have parked.
- The Android app shows how far the download of an update is, and Cancel stops it.
- packaging/sign.py signs SkyDeck.exe when a code-signing certificate is set up, and checks the signature.

### Changed

- After Later, SkyDeck offers that version again only after its next start. Check for updates still shows it.
- At each start SkyDeck deletes old downloads of itself in its download folders. It never deletes the running file or anything else.

## [1.7.0] - 2026-12-26

### Added

- SkyDeck says when a new version is out, with what is new. Download fetches the new SkyDeck.exe and checks its SHA-256. Restart into it
  closes SkyDeck and starts the new version with the same options, or Open its folder shows the file.
- The Android app looks for its own update when it opens, downloads and checks it, and hands it to Android. You still tap Install.
- Settings, Updates: Check for updates, and Automatic updates, on by default. On the PC it is for SkyDeck, in the app for the app.
- The website publishes update.json with version, notes, size and SHA-256 of both downloads.
- --update-url, to test updates with an own file or to turn them off.

### Changed

- Requests to SimBrief and the weather service ask not to be served from a cache.

## [1.6.0] - 2026-12-25

### Added

- The page on the PC shows a QR code at each start, and under **Connect phone**. The code is new at every start and after every scan.
- The Android app scans the code by itself, or opens from the camera app.
- The website offers the Android app, with a QR code to open it on a phone.

### Changed

- **One device at a time.** Other devices no longer open the dashboard without the code. Scanning cuts off the device before, and closing
  SkyDeck ends the connection. Browsers on the PC itself need no code.

### Fixed

- The Android app searched the whole Wi-Fi every 5 seconds while the PC was off; now once a minute.

## [1.5.0] - 2026-12-25

### Added

- Android app. It finds the PC by itself, speaks, keeps the screen on, and shows logbook, replays, roster and plan from the phone while the PC is off.
- "Away from home" in the settings lets your own Tailscale devices watch from anywhere. It is off by default, can be turned on only on
  the PC, and refuses every change from away.
- A website that shows what SkyDeck does, with a download that can be turned on and off.

## [1.4.0] - 2026-12-25

### Added

- Career in the logbook: rank by flying hours, streaks and 16 achievements, over all flights and for each virtual airline.
- Landing trends: touchdown rate, score and approach stability over time, filtered by aircraft and airport, with a table of averages.
- "Make a picture" draws a flight with route, altitude, times, fuel and landing score, to save or share.
- Backups of logbook, roster and settings: one by itself on each day of use, and one to download. Restoring works on the PC only,
  not during a flight, and keeps a copy of the current state. The PIN is never part of a backup.

### Changed

- The logbook knows the last 1,000 landings instead of 200. The stability of older recorded approaches is worked out at the first start.

## [1.3.0] - 2026-12-25

### Added

- The briefing compares the runways at destination and alternate: wind, length, the best one for the wind, and an estimate of the
  distance your aircraft needs on a dry, wet or snowy runway.
- First radio, first navigation receiver and transponder on the Controls page and by voice.
- Fighter panel with current, highest and lowest G, angle of attack, Mach, afterburner and remaining fuel time. New alerts for
  the G limit and for bingo fuel, which you set for each aircraft.
- Cabin announcements on flights for a virtual airline, from the welcome to the goodbye. Settings choose the flights.
- "Which runway?" for the voice co-pilot.

## [1.2.0] - 2026-12-25

### Added

- Talk to the co-pilot. It moves gear, flaps, lights, parking brake and autopilot, runs checklists with you by question and answer, and
  tells altitude, fuel, weather, arrival time and more. It answers aloud on the PC.
- Speech is recognised by Windows on the PC, without internet. Turning the microphone on needs the PIN, and it is off after each start.
- Settings for the accent, and for reacting only after "co-pilot".

### Changed

- While the PC listens, the Checklist page does not read items aloud, because the co-pilot does.

## [1.1.0] - 2026-12-25

### Added

- **Test in the simulator** under Settings: a guided list for one short flight. SkyDeck ticks off what it sees moving, asks about the
  rest and notes which remote controls the aircraft confirms.
- A report of all tested aircraft as a text file, without positions or personal data.

### Changed

- The database moves to version 5 by itself. Older versions of SkyDeck cannot open it afterwards.

## [1.0.0] - 2026-12-25

All planned features are in place. SkyDeck was tested with simulated flights, not inside MSFS yet.

### Added

- Screenshots in the README, the user guide and the configuration guide, and a script that takes them again.
- Tests that compare the documentation with the API, the command line options, the settings and the names of the buttons.

### Changed

- The README starts with pictures and groups the features.

### Fixed

- The QR code and addresses under Settings use the address given with `--lan-ip`.

## [0.9.0] - 2026-12-25

### Added

- `SkyDeck.exe`: a single file that needs no Python. It shares logbook and settings with `start.bat`, opens the page by itself and keeps
  its window open after an error.
- A build recipe and a smoke test for the .exe in `packaging/`.
- `--no-open` starts SkyDeck without opening the browser. `--licenses` prints the licenses of the software inside the .exe.
- `--check` prints the exact firewall command when other devices cannot connect.

### Fixed

- Closing the window during a flight no longer loses the last minutes of it.

## [0.8.0] - 2026-12-25

### Added

- Choice of units for weight, distance, temperature and air pressure, on the page, in the co-pilot's advice, in the checklists and
  in spoken weather.
- Optional HTTPS with `start-https.bat` or `--https`. SkyDeck makes its own certificate, and Settings shows how to trust it.
- Over HTTPS, SkyDeck can be installed as an app, opens while the PC is off and keeps the screen on during a flight.
- Aircraft profiles can hold typical takeoff speeds. The Cessna 152 and 172 have them. Settings shows which speeds are in use.
- `{fuel}` for own checklists, the planned fuel in the chosen unit.

### Changed

- The firewall rule in the setup guide now includes port 8443. It is needed only for HTTPS.
- SkyDeck needs the `cryptography` package. `start.bat` installs it by itself, which needs internet once.

### Fixed

- The A-4 Skyhawk no longer gets the Cessna 172 checklist.
- Clearing both takeoff speeds in Settings works like never having entered them.

## [0.7.0] - 2026-12-25

### Added

- Every flight is recorded. Replay it on the map and the flight display at 1, 10 or 60 times the speed.
- Export of recorded flights to Google Earth (KML) and GPX.
- Approach check: gear, flaps, sink rate, bank and speed on the final approach, from 1,000 and 500 ft.
- Roster page with a roster maker for connected flights from your base. Landings tick flights off by themselves.
- Every flight shows whether it was for IndiGo Virtual, Air India Virtual or personal. The logbook can be filtered by it, and
  the virtual airlines can be changed in Settings.
- Buttons to open a roster flight in SimBrief or use it as the flight plan.
- Records in the logbook, and a map of all routes flown.

### Changed

- Tap a flight in the logbook to open it. **Copy report** moved there.
- Settings are behind the button at the top right.
- The flight is saved every 5 minutes, so a crash of the PC loses little.
- The database moves to version 4 by itself. Older versions of SkyDeck cannot open it afterwards.

## [0.6.0] - 2026-12-25

### Added

- Moving scales for speed, altitude and heading, and a bank scale, in the flight display.
- The sky in the flight display follows the time of day in the simulator.
- A line from departure to destination shows how much of the trip is done.
- Rings for fuel, checklist progress and the landing score.

### Changed

- New design for every page, with icons, switches and a new font. On laptops and in landscape, the navigation is on the left.
- The logbook shows flights, landings and airlines as lists that fit on a phone.
- If SkyDeck starts during a flight, the departure on the dashboard comes from the plan.

## [0.5.0] - 2026-12-25

### Added

- Controls page: gear, flaps, lights, parking brake, autopilot with heading, altitude and speed, and pause.
- PIN for the controls, set on the PC itself. Without one, the controls stay off.
- SkyDeck tells you if the aircraft did not confirm a command, and refuses dangerous ones such as gear up on the ground.
- Own autopilot commands for the FlyByWire A32NX. Aircraft profiles can replace events.
- Landing, taxi, strobe, beacon and navigation lights in the telemetry.

### Security

- PINs are stored as salted hashes, and wrong ones lead to a growing wait.

### Fixed

- The next waypoint no longer runs into the next column on narrow phones.
- Closing a page could end its connection with an internal error.

### Changed

- The database moves to version 3 by itself. Older versions of SkyDeck cannot open it afterwards.

## [0.4.0] - 2026-12-25

### Added

- Checklist page with lists from cockpit preparation to shutdown. The right list opens by itself as the flight moves on.
- Checklists for Airbus, Boeing 737, larger Boeings, Cessna 172 and fighter jets, and one for any other aircraft.
- Automatic ticks for what the simulator reports, such as parking brake, gear and flaps.
- Takeoff speeds, flaps, flex temperature and fuel from the flight plan inside the checklists.
- With voice on, the next item is read aloud while the page is open.
- Own checklists as JSON files, and a choice of checklist for each aircraft.
- Shortcut to the open list in the Flight view.

## [0.3.0] - 2026-12-25

### Added

- Briefing page with the flight plan: times, fuel, runways, takeoff speeds and route.
- SimBrief import by username or pilot ID. While parked, SkyDeck loads new plans by itself.
- Plans entered by hand: departure, destination, cruise altitude and aircraft.
- METAR and TAF for departure, destination and alternate in plain language, with wind on the planned runway,
  warnings for difficult conditions and the forecast for your arrival time.
- The co-pilot reads the arrival weather shortly before the descent.
- Planned route and waypoints on the map, and the next waypoint in the trip figures.
- Airline and flight number in the logbook, totals per airline, and **Copy report** for virtual airlines.

### Changed

- With a plan, distance, time, descent and fuel figures follow the route instead of a straight line.
- Takeoff speeds and fuel reserves come from the plan when it contains them. If you also set a reserve, the
  higher one counts.
- The co-pilot tells you when you have less fuel than planned or are not at the planned departure airport.
- The logbook database moves to version 2 by itself. SkyDeck 0.2.0 cannot open it afterwards.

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
