# Configuration

Most settings are on the **Settings** page. Command line options and data files cover the rest.

## Settings page

| Setting | Default | Purpose |
| --- | --- | --- |
| V1, Rotate | empty | Takeoff speeds in knots, 20 to 250, stored for each aircraft |
| Reserve fuel | empty | In kg. Used for the low fuel and arrival fuel alerts |
| Bank angle | `35` | Limit for the bank alert in degrees, 10 to 90 |
| Alerts | all on | Each alert can be switched off, for all devices |
| Import new plans while parked | on | Checks SimBrief every 2 minutes while you are parked |
| Voice | off | Stored on each device |

The SimBrief username or pilot ID is on the **Briefing** page. The username is the one shown in the SimBrief account
settings; no password is needed.

Settings, flight plan and logbook are in `%LOCALAPPDATA%\SkyDeck\skydeck.sqlite3`. To back them up, stop SkyDeck and copy that file.
Mock mode uses `skydeck-mock.sqlite3`.

## Command line options

Usage: `.\start.bat [options]`, or `.\.venv\Scripts\python -m skydeck [options]`. `start.bat` always adds `--open`.

| Option | Default | Purpose |
| --- | --- | --- |
| `--port` | `8420` | Port of the web page. If you change it, change the firewall rule too |
| `--host` | `0.0.0.0` | Address to listen on. `127.0.0.1` allows this PC only |
| `--lan-ip` | detected | Address shown in the QR code |
| `--no-qr` | off | Do not print the QR code |
| `--open` | off | Open the page in the default browser |
| `--check` | | Check this PC for common problems and exit |
| `--data-dir` | `%LOCALAPPDATA%\SkyDeck` | Folder for settings and logbook |
| `--log-level` | `info` | `debug`, `info`, `warning` or `error` |
| `--version` | | Print the version and exit |
| `--mock` | off | Simulate a flight instead of reading MSFS |
| `--mock-speed` | `1` | Time multiplier for the simulated flight |
| `--mock-start` | `parked` | `parked`, `takeoff`, `cruise`, `descent` or `approach` |
| `--mock-drop` | off | Lose the simulated connection for 10 seconds, every this many seconds |

Example, a fast flight that starts at the descent:

```powershell
.\start.bat --mock --mock-start descent --mock-speed 5
```

## Internet services

SkyDeck contacts these services and no others:

| Service | When | What it receives |
| --- | --- | --- |
| [SimBrief](https://www.simbrief.com/) | On import, and while parked if automatic import is on | Your SimBrief username or pilot ID |
| [aviationweather.gov](https://aviationweather.gov/) | On the Briefing page, and once before the descent | Airport codes |
| [OpenStreetMap](https://www.openstreetmap.org/) | When a browser shows the map | The visible map area |

Without a SimBrief username, SkyDeck never contacts SimBrief.

## SimVars

[`skydeck/data/simvars.toml`](../skydeck/data/simvars.toml) lists every variable read from MSFS. Restart SkyDeck
after changing it.

```toml
[ias]
var = "AIRSPEED INDICATED"
unit = "knots"
use = "Indicated airspeed"
```

## Aircraft profiles

Some add-ons keep their state in private variables whose names start with `L:`. A profile in
[`skydeck/data/aircraft/`](../skydeck/data/aircraft/) tells SkyDeck to read those for one aircraft.

| Key | Required | Default | Purpose |
| --- | --- | --- | --- |
| `name` | yes | | Name in the log |
| `match` | yes | | Regular expression searched in the aircraft title, ignoring case |
| `priority` | no | `0` | The highest priority wins if several profiles match |
| `[overrides]` | no | none | Replacement `var`, and optionally `unit`, by key from `simvars.toml` |

```toml
name = "FlyByWire A32NX"
match = "a32nx"
priority = 10

[overrides]
ap_master = { var = "L:A32NX_AUTOPILOT_ACTIVE", unit = "number" }
```

Use only names confirmed by the add-on's documentation or in the simulator's developer mode. A wrong `L:` name
reads as 0 and gives no error.
