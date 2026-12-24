# Architecture

## Components

```mermaid
flowchart LR
    MSFS[MSFS 2020] <-->|SimConnect| Bridge[SimConnectSource<br>own thread]
    Mock[MockSource<br>own thread]
    Bridge -->|raw values| Hub
    Mock -->|raw values| Hub
    subgraph loop [Event loop]
        Hub[Hub<br>builds Telemetry] --> WS[WebSocket /ws]
        Hub --> REST[REST /api]
    end
    WS --> Browser[Browsers on the LAN]
    REST --> Browser
```

- **Sources** (`skydeck/sim/`) produce raw values in SimConnect units and signs. The mock imitates SimConnect
  at this level, so everything after it runs the same code in both modes.
- **`build_telemetry`** converts raw values into an immutable `Telemetry` snapshot.
- **`Hub`** keeps the latest snapshot and status and distributes both.
- **`LanOnlyMiddleware`** checks every HTTP and WebSocket request before anything else.
- **Frontend** (`skydeck/web/`) is static and has no build step.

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
    SkyDeck->>Browser: status
    loop 5 to 30 times per second
        SkyDeck->>Browser: telemetry
    end
    Note over Browser,SkyDeck: status is sent again on every change
```

Each client holds at most one unsent telemetry message; a newer one replaces it. A slow phone therefore skips
samples but never lags. Other message types are queued and always delivered. The browser reconnects by itself,
also when it receives nothing for 5 seconds during a flight, which happens after a phone wakes up.

## Rejected variables

If MSFS does not know a variable, it leaves it out of the reply, and all later values move up. The bridge
matches the error to the variable by packet number, removes it and registers the rest again. It also drops any
message whose value count does not match. A rejected variable appears as `null`.

## Planned: database

SQLite arrives in 0.3.0 for the logbook, landings and settings. The schema will be documented here.

## Planned: flight phases

The flight phase detector arrives in 0.3.0. Its state machine will be documented here.
