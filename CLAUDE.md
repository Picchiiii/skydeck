# SkyDeck: guide for AI assistants and maintainers

SkyDeck runs next to MSFS 2020 on a Windows PC, reads live data through SimConnect and serves a dashboard to
browsers on the local network. The user flies a mixed fleet: default aircraft, FlyByWire A32NX, Fenix A320,
other Airbus and Boeing types, and fighter jets. All planned phases are done; [ROADMAP.md](ROADMAP.md)
shows what is still open.

## Commands

```powershell
.\.venv\Scripts\python -m pip install -e .[dev]   # install
.\.venv\Scripts\python -m skydeck --mock          # run without MSFS
.\.venv\Scripts\python -m skydeck                 # run with MSFS
.\.venv\Scripts\python -m skydeck --mock --https  # also HTTPS on port 8443
.\.venv\Scripts\python -m pytest                  # test
.\.venv\Scripts\ruff format . ; .\.venv\Scripts\ruff check .
```

`start.bat` does the same for users. `SkyDeck.exe` is built with `packaging/skydeck.spec`; see
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#build-the-exe).

## Architecture

A source thread (`SimConnectSource` or `MockSource`) produces raw values. `call_soon_threadsafe` hands them
to the `Hub` on the event loop, which builds a `Telemetry` snapshot and pushes it to every WebSocket client.
The hub also feeds the `FlightTracker`, which detects phases, raises alerts and writes the logbook.
Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

| Path | Content |
| --- | --- |
| `skydeck/__main__.py` | Command line, start-up banner |
| `skydeck/app.py` | Creates the FastAPI app and connects its parts |
| `skydeck/access.py` | PIN, sessions and lockout for the controls |
| `skydeck/away.py` | Watching from away through Tailscale: who gets in, and what is refused |
| `skydeck/pairing.py` | The code on the PC's screen and the one device that may connect |
| `skydeck/controls.py` | Rules for commands, and confirmation from telemetry |
| `skydeck/server.py` | Runs uvicorn on one port, or two with HTTPS |
| `skydeck/standalone.py` | What differs in the .exe |
| `skydeck/certificates.py` | Own certificate authority for HTTPS |
| `skydeck/units.py` | Units in sentences; `web/js/units.js` does the same for numbers |
| `skydeck/hub.py` | Latest state, distribution to clients |
| `skydeck/network.py` | LAN address detection, LAN-only middleware |
| `skydeck/sim/` | Data sources, SimVar loading, telemetry conversion |
| `skydeck/flight/` | Phases, alerts, landings, descent and fuel maths, airports, plans, routes, weather; `tracker.py` ties them together |
| `skydeck/flight/dispatcher.py` | Fetches SimBrief plans and weather, partly by itself |
| `skydeck/flight/recording.py` | Samples of a flight; `approach.py` and `export.py` read them |
| `skydeck/flight/career.py` | Rank, streaks and achievements |
| `skydeck/flight/roster.py` | Roster, roster maker, and who a flight counts for |
| `skydeck/flight/checklists.py` | Checklist files, ticks and the choice of the open list |
| `skydeck/online.py` | The only module that uses the internet |
| `skydeck/update.py` | New versions of `SkyDeck.exe`: check, download, SHA-256 and restart; `Updates.java` does the same for the app |
| `skydeck/storage.py` | SQLite logbook and settings, on its own thread |
| `skydeck/backup.py` | Daily backups and restoring |
| `skydeck/settings.py` | Settings model with defaults |
| `skydeck/voice/` | Voice co-pilot: phrases, conversation and the speech engine |
| `skydeck/simtest.py` | Guided test in the simulator and its report |
| `skydeck/doctor.py` | `--check` and the firewall warning |
| `skydeck/api/` | REST and WebSocket endpoints |
| `skydeck/data/simvars.toml` | Every SimVar name |
| `skydeck/data/events.toml` | Every event sent to the simulator |
| `skydeck/data/networks.toml` | Destinations of airlines for the roster maker |
| `skydeck/data/aircraft/` | One profile per aircraft |
| `skydeck/data/checklists/` | One checklist file per aircraft type |
| `skydeck/web/` | Frontend: plain HTML, CSS and ES modules, no build step |
| `packaging/` | Recipe and smoke test for `SkyDeck.exe` |
| `tools/runways.py` | Makes `skydeck/data/runways.csv` from the OurAirports list |
| `tools/screenshots.py` | Takes the pictures in `docs/images` |
| `android/` | Android app: a web view around the pages, with a copy for when the PC is off |
| `website/` | Public page on Vercel; `publish.py` turns its download on or off |
| `tests/` | pytest suite |
| `docs/` | Documentation; `docs/adr/` holds design decisions |

## Conventions

- Python 3.11+, type hints everywhere, Google-style docstrings, ruff with 100-character lines.
- Comments explain why, not what.
- Field names carry units: `alt_msl_ft`, `fuel_kg`. A missing value is `None`, never 0.
- Log with `logging.getLogger(__name__)`. "MSFS is not running" is normal, so it is not a warning.
- Catch specific exceptions. Only the reconnect loop in `bridge.py` catches everything, and it logs the traceback.
- Frontend: JSDoc on exported functions. Change the DOM only when a value changed.
- UI text is plain and in sentence case. Colours have meanings, listed at the top of `app.css`.
- Icons are symbols in the sprite at the top of `index.html`; use `icon()` from `api.js` in scripts. Moving scales use `Tape` from `tape.js`.
- Conventional Commits. Each phase ends with a version bump, a changelog entry and a tag.

## How to add things

**A SimVar**
1. Add it to `skydeck/data/simvars.toml`.
2. Add a field to `Telemetry` and fill it in `build_telemetry`.
3. Add a value to `MockFlight.raw()`, in raw SimConnect units and signs.
4. To show it, add a formatter to `FIELDS` in `format.js` and an element with `data-field` in `index.html`.
5. Add it to `docs/SIMVARS.md` and `docs/API.md`. Tests fail if you miss step 2, 3 or 5.

**A control**: add the event to `skydeck/data/events.toml`, a `Control` with its rules to `CONTROLS` in `skydeck/controls.py`,
its effect to `MockFlight.apply`, a button to `index.html` and a line to `docs/SIMVARS.md`.

**An aircraft profile**: add a `.toml` file to `skydeck/data/aircraft/`. See [docs/CONFIGURATION.md](docs/CONFIGURATION.md#aircraft-profiles).

**A voice phrase**: add it to `COMMANDS` or `OTHER` in `skydeck/voice/phrases.py` and to the table in `docs/USER_GUIDE.md`. A new intent also needs an
answer in `skydeck/voice/copilot.py`. Avoid phrases that air traffic control uses.

**A step of the guided test**: add a `Step` to `STEPS` in `skydeck/simtest.py`. Values it shows need a name in `NAMES` in `simtest.js`.

**An alert**: add a `Rule` to `RULES` in `skydeck/flight/alerts.py` and a case to `tests/test_alerts.py`. The settings
page picks it up by itself. Describe it in `docs/USER_GUIDE.md`. `test_a_normal_flight_has_only_the_expected_calls`
must still pass: a false alarm is worse than a missing one.

**A setting**: add a field with a default to `Settings`, an input to `index.html` and `settings.js`, and a line to
`docs/CONFIGURATION.md`.

**An airline name**: add its ICAO code to `AIRLINES` in `skydeck/flight/plan.py`.

**A checklist**: add a `.json` file to `skydeck/data/checklists/` and a title to `test_aircraft_get_their_checklist`. The
format is in [docs/CONFIGURATION.md](docs/CONFIGURATION.md#checklists). Use `auto` only where the value is reliable: a false
tick is worse than none.

**An achievement**: add an `Achievement` to `ACHIEVEMENTS` in `skydeck/flight/career.py` and, if needed, a figure to `Progress`.

**A database table**: also decide in `storage.py` whether it belongs to `BACKED_UP` or `NOT_BACKED_UP`. Secrets never go into backups.

**A frontend file**: list it in `FILES` in `skydeck/web/sw.js`; a test fails otherwise.

**A recorded value**: add the telemetry field and its decimals to `FIELDS` in `skydeck/flight/recording.py`. Older recordings
lack it, so the replay must cope without.

**A method for the page in the Android app**: add it to `Bridge.java` with `@JavascriptInterface` and call it through `native` in `native.js`.
A new GET endpoint that should open while the PC is off goes into `KEPT` and `ALWAYS` in `Sync.java`.

## Gotchas

- `PLANE PITCH DEGREES` is negative nose up and `PLANE BANK DEGREES` is negative to the right.
  `build_telemetry` flips both; do not flip them again.
- `AircraftRequests.get()` in the SimConnect package sleeps at least 10 ms per variable. Never use it for polling.
- If SimConnect rejects a variable, it leaves it out of the reply and all later values shift.
  `bridge.py` rebuilds the definition without it.
- The package's `SIMCONNECT_RECV_EXCEPTION` struct is wrong: its `UNKNOWN_SENDID` field holds the real send id.
- An `L:` variable that does not exist reads as 0 without any error. Never add a guessed name.
- Aircraft-specific `L:` variables need MSFS 2020 Sim Update 12 or newer.
- Time in `skydeck/flight/` is simulator time, passed in as `dt`. Never use the wall clock there, or time
  acceleration breaks it.
- `PLANE ALT ABOVE GROUND` is not zero on the ground for large aircraft. The tracker subtracts the value it saw there.
- `PLANE TOUCHDOWN NORMAL VELOCITY` keeps its old value until the next landing, and some aircraft never set it.
- Browsers block speech until the user has tapped the page once.
- SimConnect calls belong on the source thread, hub calls on the event loop.
- Browsers allow service workers and the wake lock only over HTTPS or on localhost.
- Never convert units in telemetry, the tracker's numbers, the API or the database. Use `weight()` and `distance()` from `format.js`,
  or `settings.units` in Python texts. Altitudes, speeds and flex temperatures are never converted.
- In the .exe, `sys.executable` is SkyDeck.exe, not Python: never start a Python subprocess with it. Find data files relative to `__file__`.
- After closing the window, Windows gives 5 seconds. Shutdown in the lifespan has to stay faster than that.
- Cookies ignore the port, so the HTTP and HTTPS sessions have different cookie names.
- SimBrief sends numbers as text and empty elements as `{}` or `[]`. Read them only through the helpers in `plan.py`.
- Never edit an entry of `MIGRATIONS` in `storage.py`; add a new one.
- `tests/conftest.py` blocks the internet. Pass a fake `fetch` to `Dispatcher` instead.
- The clipboard API does not exist over plain HTTP; see `copy` in `logbook.js`.
- The replay borrows the flight display from the Flight view (`replay.js`). Live telemetry is not drawn meanwhile.
- Tests of the voice engine use a sound file (`-Wave`), never the microphone. PowerShell 5.1 runs `listener.ps1`, so keep it plain ASCII.
- `TRANSPONDER CODE` and `XPNDR_SET` use one hexadecimal digit for each digit of the code: 1200 is 0x1200.
- An empty `Roster` is falsy; compare with `None`.
- A device gets its own checklist changes twice, as the REST answer and over the WebSocket.
- SimConnect accepts an event even if the aircraft ignores it. Only the telemetry shows whether it worked.
- Add-on events for push buttons toggle, so send them only if the state is not yet the wanted one.

## Do

- Try every change in mock mode, at phone portrait and landscape sizes.
- Update tests, docs and the changelog together with the code.
- Say clearly what was tested in MSFS and what only in mock mode.

## Don't

- Don't hard-code SimVar or event names outside `simvars.toml`, `events.toml` and the aircraft profiles.
- Don't load anything from the internet in the frontend, except map tiles.
- Don't contact another internet service without listing it in `docs/CONFIGURATION.md`, and never send personal data
  other than the SimBrief username.
- Don't weaken `LanOnlyMiddleware`. It also protects the simulator controls.
- Don't add a path to `OPEN_PATHS` in `pairing.py` unless strangers on the Wi-Fi may read it. Never log or return the code, except to the PC itself.
- Don't change anything in a GET endpoint: devices away from home may call them all, except `HOME_ONLY` in `away.py`.
- Don't accept an update file from another site than `update.json`, or keep one whose SHA-256 differs. A failed check never interrupts.
- Don't commit the Android signing key. It is in `%USERPROFILE%\.skydeck-signing`.
- Don't send anything to the simulator except through `Controls.run`, behind the PIN check in `api/controls.py`.
- Don't serve or log anything from the `https` data folder except `authority.crt`.
- Don't log PINs or tokens, or return the PIN hash from any endpoint.
- Don't block the event loop or poll faster than `RatePolicy` allows.
