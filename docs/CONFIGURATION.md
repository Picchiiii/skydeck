# Configuration

SkyDeck 0.1.0 is configured with command line options and two kinds of data file. A settings page comes in 0.8.0.

## Command line options

Usage: `.\.venv\Scripts\python -m skydeck [options]`

| Option | Default | Purpose |
| --- | --- | --- |
| `--port` | `8420` | Port of the web page. If you change it, change the firewall rule too |
| `--host` | `0.0.0.0` | Address to listen on. `127.0.0.1` allows this PC only |
| `--lan-ip` | detected | Address shown in the QR code |
| `--no-qr` | off | Do not print the QR code |
| `--log-level` | `info` | `debug`, `info`, `warning` or `error` |
| `--version` | | Print the version and exit |
| `--mock` | off | Simulate a flight instead of reading MSFS |
| `--mock-speed` | `1` | Time multiplier for the simulated flight |
| `--mock-start` | `parked` | `parked`, `takeoff`, `cruise`, `descent` or `approach` |
| `--mock-drop` | off | Lose the simulated connection for 10 seconds, every this many seconds |

Example, a fast flight that starts at the descent:

```powershell
.\.venv\Scripts\python -m skydeck --mock --mock-start descent --mock-speed 5
```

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
