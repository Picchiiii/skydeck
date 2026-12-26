# Configuration

Most settings are on the **Settings** page. Command line options and data files cover the rest.

## Settings page

![Settings page](images/settings-laptop.webp)

| Setting | Default | Purpose |
| --- | --- | --- |
| PIN | none | 4 to 12 digits for the [remote controls](USER_GUIDE.md#controls). Can be set only in a browser on the PC itself |
| Weight | kilograms | Or pounds |
| Distance | nautical miles | Or kilometers |
| Temperature | Celsius | Or Fahrenheit. Flex temperatures stay in °C, because the aircraft's computer takes them that way |
| Air pressure | hPa | Or inHg, which also changes the spoken weather from "Q N H" to "Altimeter" |
| V1, Rotate | empty | Takeoff speeds in knots, 20 to 250, stored for each aircraft. They replace the typical speeds of the [aircraft profile](#aircraft-profiles) |
| Reserve fuel | empty | In the chosen unit. Used for the low fuel and arrival fuel alerts |
| Accent to listen for | American English | Speech recognition for the [voice commands](USER_GUIDE.md#talk-to-the-co-pilot) |
| Only react after "co-pilot" | off | Ignores voice commands without the name |
| Bank angle | `35` | Limit for the bank alert in degrees, 10 to 90 |
| G-force | `7` | Limit for the G alert, 1.5 to 12 |
| Bingo fuel | empty | In the chosen unit, stored for each aircraft |
| Cabin announcements | virtual airline flights | Or all flights, or none |
| Alerts | all on | Each alert can be switched off, for all devices |
| Automatic updates | on | Looks for a new version at each start and once a day, and asks before downloading, never during a flight. Can be changed on the PC only. In the Android app, the switch is for the app and stored on the phone |
| Import new plans while parked | on | Checks SimBrief every 2 minutes while you are parked |
| Virtual airlines | IndiGo Virtual, Air India Virtual | Airline codes and names. Flights with that code in the plan count for it |
| Away from home | off | Lets your own Tailscale devices watch. Can be changed on the PC only. See [setup](SETUP.md#10-watch-from-anywhere-optional) |
| Voice | off | Stored on each device |
| Keep the screen on during a flight | on | Stored on each device. Needs the Android app or [HTTPS](SETUP.md#8-install-it-as-an-app) |

Units apply to all devices. Altitudes stay in feet and speeds in knots, like the instruments. The logbook export and the API
always use kg and NM. Visibility follows the country: miles in the USA and Canada, kilometers elsewhere.

The SimBrief username or pilot ID is on the **Briefing** page. The username is the one shown in the SimBrief account
settings; no password is needed.

Settings, flight plan, roster, logbook and recordings are in `%LOCALAPPDATA%\SkyDeck\skydeck.sqlite3`. To back them up, stop SkyDeck and copy that file.
Mock mode uses `skydeck-mock.sqlite3`.

## Command line options

Usage: `.\start.bat [options]`, or `.\.venv\Scripts\python -m skydeck [options]`. `start.bat` always adds `--open`.
`SkyDeck.exe [options]` takes the same options.

| Option | Default | Purpose |
| --- | --- | --- |
| `--port` | `8420` | Port of the web page. If you change it, change the firewall rule too |
| `--host` | `0.0.0.0` | Address to listen on. `127.0.0.1` allows this PC only |
| `--https` | off | Also serve HTTPS. `start-https.bat` adds this option. For the .exe, add it to a [shortcut](SETUP.md#8-install-it-as-an-app) |
| `--https-port` | `8443` | Port for HTTPS. If you change it, change the firewall rule too |
| `--lan-ip` | detected | Address for other devices, if the detected one is wrong |
| `--no-qr` | off | Do not print the QR code. The code to type is still printed |
| `--open`, `--no-open` | on for the .exe | Open the page in the default browser, or do not |
| `--check` | | Check this PC for common problems and exit |
| `--data-dir` | `%LOCALAPPDATA%\SkyDeck` | Folder for settings, logbook, own checklists and HTTPS certificates |
| `--log-level` | `info` | `debug`, `info`, `warning` or `error` |
| `--update-url` | the website | Where to look for new versions, `off` to never look. For tests with an own `update.json` |
| `--version` | | Print the version and exit |
| `--licenses` | | Print the licenses of the software inside the .exe and exit |
| `--mock` | off | Simulate a flight instead of reading MSFS |
| `--mock-speed` | `1` | Time multiplier for the simulated flight |
| `--mock-start` | `parked` | `parked`, `takeoff`, `cruise`, `descent` or `approach` |
| `--mock-drop` | off | Lose the simulated connection for 10 seconds, every this many seconds |

Example, a fast flight that starts at the descent:

```powershell
.\start.bat --mock --mock-start descent --mock-speed 5
```

## Checklists

The built-in files are in [`skydeck/data/checklists/`](../skydeck/data/checklists/). To change one or add your own:

1. Create the folder `%LOCALAPPDATA%\SkyDeck\checklists`.
2. Copy a built-in file into it. With the same file name it replaces the built-in one; with a new name it is added.
3. Edit it with a text editor, then open the **Checklist** page again. A restart is not needed.

Leave the built-in files as they are, because an update overwrites them. If your file has a mistake, the page says where,
and the built-in one stays in use.

```json
{
  "name": "My A320",
  "match": "a320|a32nx|fenix",
  "priority": 20,
  "lists": [
    {
      "title": "Before takeoff",
      "when": "taxi_out",
      "items": [
        {"item": "Flaps", "action": "Takeoff setting", "plan": "Configuration {flaps}", "auto": {"flaps_index": {"min": 1}}},
        {"item": "Parking brake", "action": "Released", "auto": {"parking_brake": false}},
        {"item": "Cabin", "action": "Ready"}
      ]
    }
  ]
}
```

| Key | Required | Purpose |
| --- | --- | --- |
| `name` | yes | Name in the list of checklists |
| `match` | yes | Regular expression searched in the aircraft title, ignoring case |
| `priority` | no | The highest priority wins if several files match. Default `0` |
| `unreliable` | no | Values not to use for automatic ticks, by regular expression for the title, such as `{"fenix": ["parking_brake"]}` |
| `when` | yes | `before_start`, `taxi_out`, `takeoff`, `climb`, `cruise`, `descent`, `approach`, `taxi_in` or `shutdown` |
| `item`, `action` | yes | What to check, and the wanted state |
| `plan` | no | Shown instead of `action` when the plan has the values: `{v1}`, `{vr}`, `{v2}`, `{flaps}`, `{flex_c}`, `{fuel}` (with the chosen unit), `{fuel_kg}`, `{cruise_ft}` |
| `auto` | no | Ticks the item when all conditions are true: `true`, `false` or limits with `min` and `max`. Field names are in [API.md](API.md#telemetry) |

## Internet services

SkyDeck contacts these services and no others:

| Service | When | What it receives |
| --- | --- | --- |
| [SimBrief](https://www.simbrief.com/) | On import, and while parked if automatic import is on | Your SimBrief username or pilot ID |
| [aviationweather.gov](https://aviationweather.gov/) | On the Briefing page, and once before the descent | Airport codes |
| [OpenStreetMap](https://www.openstreetmap.org/) | When a browser shows the map | The visible map area |
| [The SkyDeck website](https://skydeck-copilot.vercel.app) | At each start and once a day if **Automatic updates** is on, and on **Check for updates**. The file only after you tap **Download** | Nothing but the request |

The **Plan in SimBrief** button on the Roster page opens SimBrief in your browser, with the airports, airline, flight number and
aircraft type in the address. SkyDeck itself does not contact it then.

If **Away from home** is on, SkyDeck asks the Tailscale program on your PC for its address. Tailscale, not SkyDeck, then connects your
devices and has its own [privacy policy](https://tailscale.com/privacy-policy). The Android app talks to your PC and to no other service, except for map tiles and the SkyDeck website, for its updates.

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
[`skydeck/data/aircraft/`](../skydeck/data/aircraft/) tells SkyDeck to read those for one aircraft. It can also
hold the usual takeoff speeds.

| Key | Required | Default | Purpose |
| --- | --- | --- | --- |
| `name` | yes | | Name in the log |
| `match` | yes | | Regular expression searched in the aircraft title, ignoring case |
| `priority` | no | `0` | The highest priority wins if several profiles match |
| `[overrides]` | no | none | Replacement `var`, and optionally `unit`, by key from `simvars.toml` |
| `[events]` | no | none | Replacement event names by command from `events.toml` |
| `[v_speeds]` | no | none | Typical `v1` and `vr` in knots |

The co-pilot uses the first takeoff speeds it finds: those of the flight plan, then those from the settings, then those of the
profile. Speeds typed in after a plan was loaded come first. Only the Cessna 152 and 172 have built-in speeds, because those of
airliners and fighters change with weight, flaps and weather. A wrong callout is worse than none.

```toml
name = "FlyByWire A32NX"
match = "a32nx"
priority = 10

[overrides]
ap_master = { var = "L:A32NX_AUTOPILOT_ACTIVE", unit = "number" }

[events]
ap_heading = "A32NX.FCU_HDG_SET"
```

Use only names confirmed by the add-on's documentation or in the simulator's developer mode. A wrong `L:` name
reads as 0 and gives no error.
