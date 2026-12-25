# Architecture

## Components

```mermaid
flowchart LR
    REST -->|PIN, rules| Controls[Controls]
    Controls -->|commands| Bridge
    MSFS[MSFS 2020] <-->|SimConnect| Bridge[SimConnectSource<br>own thread]
    Mock[MockSource<br>own thread]
    Bridge -->|raw values| Hub
    Mock -->|raw values| Hub
    subgraph loop [Event loop]
        Hub[Hub<br>builds Telemetry] --> WS[WebSocket /ws]
        Hub --> REST[REST /api]
        Hub --> Tracker[FlightTracker<br>phases, alerts, landings]
        Tracker -->|alerts, landings| Hub
        Tracker -->|phase, plan| Checklists[ChecklistRunner]
        Checklists -->|ticks| Hub
        Dispatcher[Dispatcher<br>plans, weather] --> Tracker
        Dispatcher -->|alerts| Hub
    end
    Mic[Windows speech engine<br>own process] <-->|words, replies| Voice[VoiceCopilot]
    Voice --> Controls
    Voice --> Checklists
    Tracker --> DB[(SQLite<br>own thread)]
    DB --> REST
    Dispatcher <-->|HTTPS| Net[SimBrief<br>aviationweather.gov]
    Dispatcher --> REST
    WS --> Browser[Browsers on the LAN]
    REST --> Browser
```

- **Sources** (`skydeck/sim/`) produce raw values in SimConnect units and signs. The mock imitates SimConnect
  at this level, so everything after it runs the same code in both modes.
- **`build_telemetry`** converts raw values into an immutable `Telemetry` snapshot.
- **`Hub`** keeps the latest snapshot and status and distributes both.
- **`FlightTracker`** (`skydeck/flight/`) follows the flight. It knows neither the network nor the clock: it receives
  telemetry and elapsed simulator time, and returns messages through a callback. Tests fly whole flights through it.
- **`Dispatcher`** fetches SimBrief plans and weather. Requests run on a worker thread through `skydeck/online.py`, the
  only module that uses the internet.
- **`ChecklistRunner`** keeps the ticks, so all devices show the same. It sends a message only when something changed.
- **`Roster`** keeps the flights to fly in memory and saves every change. The tracker asks it who the current flight is for
  and ticks off the matching entry after a landing.
- **`Recording`** collects samples during a flight: every 0.5 s below 500 ft, every second below 3,000 ft and on the ground, and
  every 5 s otherwise. It is saved every 5 minutes, after landing and at the end.
- **`Controls`** checks commands and passes them to the source. **`Access`** decides who may send them.
- **`SimTest`** (`skydeck/simtest.py`) watches the telemetry of a real flight for the guided test and collects the report.
- **`VoiceCopilot`** (`skydeck/voice/`) turns recognised words into commands, checklist answers and spoken replies. The speech engine
  of Windows runs in a process of its own; see [the decision record](adr/0013-offline-voice.md).
- **`Runways`** (`skydeck/flight/runways.py`) ranks landing runways for the briefing and the voice co-pilot. Its data ships with SkyDeck.
- **`Cabin`** (`skydeck/flight/cabin.py`) decides when the tracker speaks to the passengers.
- **`Storage`** runs all SQLite work on one worker thread. Writes return at once.
- **`career.py`** works out rank, streaks and achievements from the logbook on every request, so nothing can get out of step.
- **`Backups`** (`skydeck/backup.py`) runs on the storage thread. A backup is an SQLite copy without the PIN. Restoring copies rows of
  known tables into the open database, never the file itself, because a file may come from anywhere.
- **`LanOnlyMiddleware`** checks every HTTP and WebSocket request before anything else.
- **`DualServer`** (`skydeck/server.py`) serves the application on a second port when HTTPS is on. `certificates.py` makes the
  certificates; see [the decision record](adr/0011-own-certificate-authority.md).
- **`standalone.py`** holds what differs in `SkyDeck.exe`. Its window stays open after an error.
- Closing the console window stops the server first, so the current flight is saved (`stop_when_window_closes` in `server.py`).
- **Frontend** (`skydeck/web/`) is static and has no build step.

## Units

Telemetry, tracker, API and database always use the unit in the field name. Conversion happens at the last step: in `units.js` for
numbers, and in `skydeck/units.py` for sentences made on the server. The `units` message is the first after `hello`, so nothing
is drawn in the wrong unit.

## Offline start

Over HTTPS or on the PC itself, the browser runs the service worker `sw.js`. It asks SkyDeck first and falls back to its copy of
the page after 3 seconds. If the page came from the copy, so do all of its scripts, which keeps versions from mixing. It never
stores anything from `/api`.

## Android app

`android/` is a web view around the pages of the PC, in plain Java. `MainActivity` checks every 5 seconds whether the PC answers: first at the
home address, then at the Tailscale address, then by a search of the home network. It accepts only the PC with the known id, and needs a new code after each start
of SkyDeck. `ScanActivity` reads it with ZXing. `Sync` copies the files listed in `sw.js`,
the logbook, flights and recordings into `Store`. While the PC is off, `shouldInterceptRequest` answers from there. `Bridge` offers speech, saving,
sharing and the wake lock to `native.js`. See [the decision record](adr/0014-away-through-tailscale.md).

## Threads and the event loop

The source runs on its own thread because SimConnect calls can block. It passes data to the event loop with
`loop.call_soon_threadsafe`. Everything else runs on the event loop, so the hub needs no locks.

SkyDeck requests one sample at a time, on its own timer, and then sleeps until SimConnect signals that a
message arrived. The rate follows the flight:

| Situation | Rate |
| --- | --- |
| Stationary on the ground | 5 Hz |
| Otherwise | 10 Hz |
| Sinking below 200 ft, and 5 seconds beyond | 30 Hz |

## Connection states

```mermaid
stateDiagram-v2
    [*] --> waiting
    waiting --> loading: SimConnect opens
    loading --> live: data arrives
    live --> paused: pause
    paused --> live: resume
    live --> menu: flight ends
    menu --> live: flight starts
    live --> loading: no data for 3 s
    live --> waiting: MSFS closes
```

MSFS can close in any state, which always leads to `waiting`. SkyDeck then tries again every 5 seconds.

## WebSocket flow

```mermaid
sequenceDiagram
    Browser->>SkyDeck: connect /ws
    SkyDeck->>Browser: hello
    SkyDeck->>Browser: units
    SkyDeck->>Browser: status
    loop 5 to 30 times per second
        SkyDeck->>Browser: telemetry
    end
    loop every second
        SkyDeck->>Browser: copilot
    end
    SkyDeck->>Browser: alert, landing (when they happen)
    Note over Browser,SkyDeck: status is sent again on every change
```

Each client holds at most one unsent telemetry message; a newer one replaces it. A slow phone therefore skips
samples but never lags. Other message types are queued and always delivered. The browser reconnects by itself,
also when it receives nothing for 5 seconds during a flight, which happens after a phone wakes up.

## Rejected variables

If MSFS does not know a variable, it leaves it out of the reply, and all later values move up. The bridge
matches the error to the variable by packet number, removes it and registers the rest again. It also drops any
message whose value count does not match. A rejected variable appears as `null`.

## Flight phases

```mermaid
stateDiagram-v2
    [*] --> parked
    parked --> taxi: moving
    taxi --> takeoff: over 40 kt
    takeoff --> taxi: rejected, under 30 kt
    takeoff --> climb: above 1,000 ft
    climb --> cruise: level for 30 s
    cruise --> climb: climbing
    cruise --> descent: over 300 ft/min down
    descent --> cruise: level for 30 s
    descent --> climb: climbing
    descent --> approach: below 2,500 ft with gear and flaps, or below 1,000 ft
    approach --> climb: go-around
    approach --> landed: touchdown
    landed --> takeoff: touch and go
    landed --> taxi: under 30 kt
    taxi --> parked: stopped, brake set or engine off
```

Vertical speed is smoothed over 6 seconds, and most conditions must hold for a few seconds. Touchdown leads to `landed`
from every airborne phase. If SkyDeck starts during a flight, the first sample decides the phase.

A position jump or a different aircraft means that another flight was loaded; the tracker then starts again. A lost
connection alone does not end a flight.

## Flight plans

`plan.py` converts SimBrief's answer into a `FlightPlan` in SkyDeck's units. SimBrief sends every number as text and
empty elements as `{}` or `[]`, so the parser accepts all of these. The mock plan `skydeck/data/mock_plan.json` has
SimBrief's format and goes through the same parser.

`RouteTracker` finds the current leg: the one where flying by way of the aircraft is hardly a detour. It only moves
forward, which keeps routes that cross themselves in order. More than 40 NM of detour means that the route is not being
flown, and the direct distance is used.

A plan counts for a flight only if the flight started at the plan's departure airport. Otherwise its speeds, fuel limits
and flight number are ignored, so an old plan cannot cause false alarms. After parking at the end of a flight, the plan
is put aside and its id is remembered, so that automatic import does not load it again.

## Checklists

A stage is a phase of flight that also knows the direction: taxiing before takeoff is `taxi_out`, after landing
`taxi_in`. When the stage changes, the first unfinished list of the new stage opens. A finished list opens the next one
of the same stage.

Automatic conditions are tested only in the open list, and an automatic tick goes away when its condition no longer
holds. Finished lists stay finished, although switches move later. Ticks made by hand always stay. After a go-around
or touch-and-go, the lists from the climb onwards start again. All ticks are cleared for another aircraft, a newly loaded
flight or when taxiing again after parking. They are not stored on disk.

## Remote controls

```mermaid
sequenceDiagram
    Browser->>SkyDeck: PIN
    SkyDeck->>Browser: session cookie
    Browser->>SkyDeck: gear_down
    Note over SkyDeck: session valid? possible now?
    SkyDeck->>MSFS: GEAR_DOWN
    MSFS->>SkyDeck: telemetry with gear lever down
    SkyDeck->>Browser: done
```

- Commands go through a queue to the source thread, which owns the SimConnect connection. They leave with the next
  message or poll, at most 200 ms later. A command older than 2 seconds is dropped, so that none runs late after a lost
  connection.
- SimConnect does not say whether an aircraft reacted. SkyDeck therefore watches the telemetry for 3 seconds and
  reports `unconfirmed` if the state does not change. Add-ons with their own logic often behave this way.
- Push-button events of add-ons toggle. SkyDeck sends a command only if the aircraft is not yet in the wanted state.

Protection works in layers. [`LanOnlyMiddleware`](adr/0005-lan-only.md) blocks strangers and other websites. The PIN
can be set only from the PC. It is stored as a salted scrypt hash and never leaves the server. After 5 wrong PINs, all
devices wait 30 seconds, doubling up to 15 minutes. Sessions are random tokens in an `HttpOnly`, `SameSite=Strict`
cookie (also `Secure` over HTTPS), last 12 hours and end when SkyDeck restarts. Over HTTP, someone who can record the Wi-Fi traffic can read the
PIN; see [the decision record](adr/0010-pin-for-controls.md).

## Landing measurement

The sink rate comes from `PLANE TOUCHDOWN NORMAL VELOCITY` if the variable changed at touchdown. Otherwise the last
vertical speed before contact is used, sampled at 30 Hz. After a bounce, the hardest contact counts. The highest G-force
within 1.5 seconds of each contact is kept. The result is final after 4 seconds on the ground.

## Database

`PRAGMA user_version` holds the schema version, now 6. `MIGRATIONS` in `storage.py` upgrades older files; SkyDeck refuses to
open a newer one.

```mermaid
erDiagram
    flights ||--o{ landings : has
    flights ||--o| recordings : has
    flights ||--o| approaches : has
    flights {
        text id PK
        text started_at "UTC"
        text aircraft
        text airline "ICAO code, since version 2"
        text callsign "since version 2"
        text departure "ICAO"
        text arrival "ICAO"
        real block_s
        real air_s
        real distance_nm
        real fuel_used_kg
        real max_alt_ft
        int complete "parked after landing"
        text virtual_airline "chosen in the logbook; empty is personal, since version 4"
    }
    recordings {
        text flight_id PK "since version 4"
        int samples
        blob data "gzip of JSON, one list per value"
    }
    approaches {
        text flight_id PK "since version 6"
        int stable_ft "1000, 500, 0 for not stable, empty if it could not be judged"
    }
    roster {
        text id PK "since version 4"
        text value "JSON"
    }
    landings {
        int id PK
        text flight_id FK
        text at "UTC"
        text airport "ICAO"
        int fpm
        real g_force
        real pitch_deg
        real bank_deg
        real ias_kt
        real gs_kt
        real headwind_kt
        real crosswind_kt
        int bounces
        int score
        text label
    }
    simtest {
        int id PK "always 1, since version 5"
        text value "JSON"
    }
    plan {
        int id PK "always 1"
        text current "JSON"
        text finished_id "last flown plan"
    }
    access {
        int id PK "always 1"
        text pin_hash "salted scrypt"
    }
    settings {
        int id PK "always 1"
        text value "JSON"
    }
```
