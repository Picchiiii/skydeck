# API

Base address: `http://<PC address>:8420`. All responses are JSON. Requests from outside the local network, or with a
foreign `Host` or `Origin` header, get status 403. An interactive page is at `/api/docs`.

## The connected device

One device besides the PC can use the API. Until it has sent the code from the PC's screen to `POST /api/pair`, everything except `/api/version` and
`/api/pair` returns 401, and the WebSocket closes. Requests from the PC itself need no code.

## Away from home

Devices in the user's own Tailscale network may only read, and only if `away` is on. Everything except GET, HEAD, the WebSocket and
`POST /api/pair` returns 403, and so do `/api/backup` and `/api/backups`. `hello` says `"away": true` to them. `away` can be changed only on the PC itself.

## REST

### GET /api/version

```json
{"name": "SkyDeck", "version": "1.6.0"}
```

### GET /api/pair

Tells a device which PC this is and whether it is connected. `id` is random and stays the same, so that the Android app recognises the PC at
another address. `away_url` is `null` unless the device is connected and watching from away is ready.

```json
{"name": "SkyDeck", "id": "5f0c…", "version": "1.6.0", "connected": true, "away_url": "http://100.101.102.103:8420"}
```

### POST /api/pair

Connects this device with the code from the PC's screen, in upper or lower case, with or without the dash. Sets the cookie
`skydeck_device` and cuts off the device before. 403 if the code is wrong or was used.

```json
{"key": "K7QM-3XFP"}
```

### DELETE /api/pair

Cuts the connected device off. Works on the PC and on that device.

### GET /api/status

`status` is one of the [connection states](#status). `clients` is the number of open dashboards.

```json
{"status": "live", "mock": false, "clients": 2}
```

### GET /api/telemetry

Returns the latest [telemetry](#telemetry) object, or status 503 if there is none:

```json
{"detail": "No data from the simulator yet"}
```

### GET /api/copilot

Returns the latest [copilot](#copilot) object.

### PUT /api/destination

Sets the destination, or clears it with `null`. Returns the new [copilot](#copilot) object, or status 404 for an unknown
code.

```json
{"icao": "LSGG"}
```

### GET /api/controls

Returns whether this browser may control the simulator. `can_set_pin` is true only on the PC itself. `wait_s` is the time
until the next PIN is accepted after too many wrong ones.

```json
{"pin_set": true, "unlocked": false, "can_set_pin": false, "wait_s": 0, "pc_url": "http://localhost:8420"}
```

### POST /api/controls/unlock

Checks the PIN and sets a session cookie that is valid for 12 hours. Returns the same object as `GET /api/controls`.
Status 403 means a wrong PIN, 429 too many wrong ones; `Retry-After` then holds the seconds to wait.

```json
{"pin": "2468"}
```

### POST /api/controls/lock

Ends the session of this browser.

### PUT /api/controls/pin

Sets the PIN, 4 to 12 digits, or removes it with `null`. All sessions end. Requests that do not come from the PC itself
get status 403.

```json
{"pin": "2468"}
```

### POST /api/controls

Runs a [command](SIMVARS.md#control-events). `value` is needed for `ap_heading`, `ap_altitude` and `ap_speed`, and not
allowed otherwise. The answer comes when the aircraft shows the effect, after 3 seconds at most.

```json
{"command": "ap_altitude", "value": 12000}
```

```json
{"result": "done"}
```

| Result | Meaning |
| --- | --- |
| `done` | The aircraft shows the new state |
| `already` | Nothing was sent, because the aircraft was in that state |
| `unconfirmed` | Sent, but the aircraft did not show the new state |

Status 401 means that the PIN is needed, 404 that the command does not exist, and 409 that it is not possible now;
`detail` says why.

### PUT /api/controls/voice

Turns the voice co-pilot on or off. On needs the PIN session (status 401) and a working speech engine (409); off always works. Returns the
[voice](#voice) object.

```json
{"on": true}
```

### GET /api/checklist

Returns the [checklist](#checklist) object. Changed checklist files are read first.

### PUT /api/checklist/item

Ticks or clears an item and returns the checklist object. Lists and items count from 0. `id` is the checklist the
request is meant for; status 409 means that another one is in use now, and 404 that there is no such item.

```json
{"id": "airbus", "list": 0, "item": 2, "done": true}
```

### PUT /api/checklist/open

Opens a list on all devices and returns the checklist object. Errors are the same as for items.

```json
{"id": "airbus", "list": 1}
```

### POST /api/checklist/reset

Clears all ticks and returns the checklist object.

### GET /api/plan

Returns the current flight plan, or `null`. Weights are in kg, times in Unix seconds. `takeoff`, `fuel`, `alternate`
and most other values can be `null` or empty, especially in plans entered by hand.

```json
{
  "id": "100000001", "source": "simbrief", "created_at": 1798156800,
  "airline": "IGO", "airline_name": "IndiGo", "flight_number": "2045", "callsign": "IGO2045",
  "aircraft": "A320-251N", "registration": "VT-ABC",
  "origin": {"icao": "VIDP", "name": "Indira Gandhi Intl", "runway": "28", "lat": 28.5665, "lon": 77.1031, "elevation_ft": 777},
  "destination": {"icao": "VABB", "name": "Chhatrapati Shivaji", "runway": "27", "lat": 19.0887, "lon": 72.8679, "elevation_ft": 39},
  "alternate": null, "cruise_ft": 35000, "route": "…", "distance_nm": 650, "ete_min": 105, "departs_at": 1798192800,
  "passengers": 170, "cost_index": "20",
  "fuel": {"ramp": 7600, "trip": 4300, "alternate": 1500, "reserve": 1100, "landing": 3000},
  "takeoff": {"v1": 138, "vr": 140, "v2": 144, "flaps": "1", "flex_c": 55},
  "waypoints": [{"ident": "VIDP", "lat": 28.5665, "lon": 77.1031, "altitude_ft": null, "airway": ""}]
}
```

### POST /api/plan/simbrief

Imports the latest plan of the SimBrief user in the settings and returns it. Status 502 means that SimBrief could not
be reached or had no usable plan; `detail` says why.

### PUT /api/plan

Creates a direct plan. `cruise_ft` and `aircraft` are optional. Returns the plan, or status 404 for an unknown airport.

```json
{"origin": "VIDP", "destination": "VABB", "cruise_ft": 35000, "aircraft": "A320neo"}
```

### DELETE /api/plan

Removes the plan.

### GET /api/briefing

Returns the plan and the decoded weather at its airports, or at the destination if there is no plan. Reports are at
most 5 minutes old. If the weather service fails, `error` has a message and `weather` is empty.

```json
{
  "plan": null,
  "weather": [{
    "role": "Destination", "icao": "VABB", "name": "Chhatrapati Shivaji",
    "metar": {
      "raw": "METAR VABB 241900Z 29004KT 1800 HZ NSC 24/19 Q1013 NOSIG", "observed_at": 1798138800,
      "text": "Wind 290° 4 kt. Visibility 1.8 km. Haze.", "temperature": "24 °C, dew point 19 °C",
      "qnh": "1013 hPa (29.91 inHg)", "category": "IFR",
      "runway_wind": {"runway": "27", "headwind_kt": 4, "crosswind_kt": 1}, "cautions": []
    },
    "taf": {"raw": "TAF …", "periods": [
      {"from": 1798146000, "to": 1798174800, "label": "Changing to", "text": "Visibility 2.2 km. Mist.", "at_arrival": true, "cautions": []}
    ]},
    "landing": {"state": "dry", "runways": [
      {"runway": "27", "length_ft": 9930, "hard": true, "headwind_kt": 4, "crosswind_kt": 1, "needed_ft": 5600, "long_enough": true, "planned": true, "best": true}
    ]}
  }],
  "error": null
}
```

`landing` ranks the runways, the best first. It is `null` for the departure and for airports without runway data. `state` is `dry`, `wet` or
`snow`. `needed_ft` is `null` until an aircraft with a known stall speed is loaded.

### GET /api/airports?q=geneva

Finds up to 8 airports by code, city or name. `size` is `L`, `M` or `S`.

```json
[{"icao": "LSGG", "name": "Geneva International Airport", "city": "Geneva", "lat": 46.2381, "lon": 6.10895, "elevation_ft": 1411.0, "size": "L"}]
```

### GET /api/track

Returns the path of the current flight as latitude and longitude.

```json
{"points": [[47.4535, 8.5565], [47.4552, 8.569]]}
```

### GET /api/settings

```json
{
  "alerts": [{"id": "heights", "label": "Height callouts, 1,000 to 10 ft", "on": true}],
  "reserve_kg": 1500,
  "bank_limit_deg": 35,
  "g_limit": 7,
  "bingo_kg": {},
  "cabin": "airline",
  "units": {"weight": "kg", "distance": "nm", "temperature": "c", "pressure": "hpa"},
  "v_speeds": {"Airbus A320 Neo Asobo": {"v1": 135, "vr": 140}},
  "checklists": {"DA40-NG Asobo": "c172"},
  "simbrief_user": "",
  "simbrief_auto": true,
  "auto_update": true,
  "voice_language": "en-US",
  "away": false,
  "voice_name_first": false,
  "virtual_airlines": {"IGO": "IndiGo Virtual", "AIC": "Air India Virtual"}
}
```

### PATCH /api/settings

Changes only what the request contains and returns all settings. `virtual_airlines` is replaced as a whole. Invalid values give status 422. Here `alerts` is an
object:

```json
{"alerts": {"bank": false}, "reserve_kg": 1500}
```

### GET /api/logbook

Returns all flights, the last 1,000 landings, newest first, and totals per airline. The database columns are described in
[ARCHITECTURE.md](ARCHITECTURE.md#database).

```json
{
  "totals": {"flights": 1, "air_s": 1647.0, "distance_nm": 127.8, "airports": 2, "favourite_aircraft": "Airbus A320 Neo Asobo"},
  "airlines": [{"airline": "IGO", "name": "IndiGo", "flights": 1, "air_s": 1647.0, "distance_nm": 127.8}],
  "flights": [{"id": "f27e…", "operation": "IGO", "operation_name": "IndiGo Virtual", "rostered": true, "recorded": true, "airline": "IGO", "callsign": "IGO2045", "departure": "LSZH", "arrival": "LSGG", "landing_fpm": 160, "landing_score": 81, "landing_label": "Smooth"}],
  "landings": [{"id": 1, "flight_id": "f27e…", "airport": "LSGG", "fpm": 160, "score": 81, "label": "Smooth", "approach_stable_ft": 1000}]
}
```

`approach_stable_ft` is 1000, 500, or 0 for an approach that was not stable. It is `null` without a recording, and for all but the last
landing of a flight.

`operation` says who the flight counts for: the code of a virtual airline, or `""` for a personal flight. `virtual_airline`
holds the choice made in the logbook, or `null` if SkyDeck decided.

### GET /api/career

Returns a career over all flights, then one for each virtual airline and for personal flights. Only flights that ended with parking count.
`operation` is `null` for all flights. `unit` is `h`, `nm`, `kt` or empty. All 16 achievements are listed.

```json
[{
  "operation": null, "name": "All flights", "flights": 12, "hours": 21.5, "rank": "First officer", "rank_from_h": 20,
  "next_rank": {"title": "Senior first officer", "hours": 60}, "streak_days": 2, "best_streak_days": 4,
  "achievements": [{"id": "flights_10", "title": "Regular", "text": "Complete 10 flights", "value": 10, "goal": 10, "unit": "", "earned_on": "2026-12-20"}]
}]
```

### GET /api/backups

Lists the automatic backups, newest first. `can_restore` is true, and `folder` is filled, only in a browser on the PC.

```json
{"automatic": [{"name": "skydeck-2026-12-25.skydeck", "made_at": "2026-12-25T09:00:00+00:00", "size_bytes": 94208, "before_restore": false}], "can_restore": false, "folder": null}
```

### GET /api/backup

Downloads logbook, roster and settings as one file, without the PIN.

### PUT /api/backup

Replaces logbook, roster and settings with a downloaded backup, sent as the request body. Works on the PC only (403), not during
a flight (409), and refuses files it cannot use (422).

```json
{"flights": 12}
```

### POST /api/backups/{id}/restore

The same for an automatic backup. The id is its `name`.

### GET /api/update

The running and the newest version, as SkyDeck last saw it on the website, and the state of the download. `latest` is `null`
until a check worked. `download.state` is `idle`, `downloading`, `ready` or `failed`. `dismissed` is true after **Later** for
this version, until SkyDeck starts again. `in_flight` is true from taxi to parking, when the page waits with its offer. `can_download` is true only in a browser
on the PC, `can_restart` only there and in `SkyDeck.exe`.

```json
{
  "installed": "1.6.0", "auto": true, "checked": true, "error": null, "newer": true,
  "latest": {"version": "1.7.0", "notes": "Added:\n- Automatic updates.", "size": 21113862},
  "download": {"state": "idle", "received": 0, "error": null},
  "dismissed": false, "in_flight": false, "can_download": true, "can_restart": true
}
```

### POST /api/update/check

Asks the website now and returns the same object. A failure is reported in `error`, never as an error status. On the PC only (403).

### POST /api/update/download

Downloads the newest `SkyDeck.exe` next to the running one, or to `%LOCALAPPDATA%\SkyDeck\updates` if that folder is read-only,
and checks its size and SHA-256. Answers when it is done; a damaged or failed download ends in `failed` and leaves no file behind.
409 if there is nothing newer. On the PC only (403).

### POST /api/update/restart

Closes SkyDeck and starts the downloaded version in place of the running `SkyDeck.exe`, with the same options. Refused during a
flight (409), from source (409) and away from the PC (403).

```json
{"restarting": true}
```

### POST /api/update/later

Stops SkyDeck from offering the newest version by itself until it starts again. **Check for updates** still shows it. Returns the
same object as `GET /api/update`. On the PC only (403).

### POST /api/update/folder

Shows the downloaded file in Explorer. On the PC only (403).

### GET /api/logbook.csv

Downloads all flights as CSV.

### GET /api/flights/{id}

Returns one flight with a judgement of its last approach. `approach` is `null` without a recording or a landing. `ok_from_ft`
and `stable_from_ft` are 1000, 500 or `null`.

```json
{
  "id": "f27e…", "departure": "VIDP", "arrival": "VABB", "departure_city": "New Delhi", "arrival_city": "Mumbai", "operation_name": "IndiGo Virtual", "recorded": true,
  "approach": {
    "stable_from_ft": 500,
    "checks": [{"label": "Sink rate", "ok_from_ft": 500, "detail": "Up to 820 ft/min"}]
  }
}
```

### PATCH /api/flights/{id}

Chooses who a flight counts for: a code from the settings, `""` for personal, or `null` to let SkyDeck decide. Returns
the flight.

```json
{"operation": "AIC"}
```

### GET /api/flights/{id}/recording

Returns the samples as one list per value. `t` is seconds in the simulator since the flight began, `height_ft` the height
of the wheels above the ground. All other names are those of [telemetry](#telemetry).

```json
{"t": [0.1, 1.1], "height_ft": [0, 0], "lat": [28.5562, 28.5563], "lon": [77.1, 77.1001], "ias_kt": [8.0, 11.5]}
```

### GET /api/flights/{id}/kml and /api/flights/{id}/gpx

Download the flight for Google Earth or as a GPX 1.1 track. Status 404 means that the flight has no recording.

### GET /api/routes

Returns the routes in the logbook with the positions of both airports.

```json
[{"departure": "VIDP", "arrival": "VABB", "flights": 3, "path": [[28.55563, 77.09519], [19.0887, 72.8679]]}]
```

### GET /api/roster

Returns all roster entries by date. `minutes` is an estimate. `flight_id` links to the logbook once the flight is flown.

```json
{
  "virtual_airlines": {"IGO": "IndiGo Virtual"},
  "duties": [{
    "id": "9b1c…", "date": "2026-12-26", "virtual_airline": "IGO", "virtual_airline_name": "IndiGo Virtual", "callsign": "IGO2045",
    "origin": "VIDP", "origin_city": "New Delhi", "destination": "VABB", "destination_city": "Mumbai",
    "aircraft": "A20N", "distance_nm": 614, "minutes": 110, "done": false, "flight_id": null
  }]
}
```

### POST /api/roster

Adds one flight and returns it like above. `virtual_airline`, `callsign` and `aircraft` may be left out.

```json
{"date": "2026-12-26", "virtual_airline": "IGO", "callsign": "IGO2045", "origin": "VIDP", "destination": "VABB", "aircraft": "A20N"}
```

### POST /api/roster/make

Makes up to 100 connected flights from and back to a base, adds them and returns them.

```json
{"virtual_airline": "IGO", "base": "VIDP", "start": "2026-12-26", "days": 5, "flights_per_day": 2, "max_minutes": 180, "international": false, "aircraft": "A20N"}
```

### PATCH /api/roster/{id}

Marks a flight as flown or not with `{"done": true}`, and returns the whole roster.

### POST /api/roster/remove

Removes the entries in `{"ids": ["9b1c…"]}`, and returns the whole roster.

### GET /api/connect

Returns the addresses for other devices and, on the PC only, the code that connects a device. `code` is `null` on other
devices and without a network. `device` is the connected device, or `null`.

```json
{"urls": ["http://192.168.1.20:8420"], "secure_urls": ["https://192.168.1.20:8443"], "https_start": "SkyDeck.exe --https", "code": {"text": "K7QM-3XFP", "qr_svg": "<svg …>"}, "device": {"name": "iPhone", "since": 1798211000}, "on_pc": true, "version": "1.6.0", "away": {"on": true, "installed": true, "url": "http://100.101.102.103:8420"}}
```

`away.url` is `null` while watching from away is off or Tailscale is not connected.

### GET /api/certificate

Returns the certificate that a device must trust to use HTTPS, as `application/x-x509-ca-cert`. 404 when HTTPS is off.

### GET /api/simtest

Returns the test results of the current aircraft. `state` is `ok`, `bad` or `open`. `auto` marks steps that SkyDeck can tick off by itself,
and `answered` those with the user's judgement. `shown` names the values to compare. `missing` lists telemetry fields that never
arrived, `problems` the names that MSFS rejected.

```json
{
  "aircraft": "Airbus A320 Neo Asobo", "profile": null,
  "steps": [{
    "id": "gear", "group": "In flight", "title": "Landing gear", "how": "Raise the gear after takeoff and lower it to land.",
    "shown": ["gear"], "auto": true, "answered": false, "state": "ok", "note": ""
  }],
  "controls": [{"command": "gear_up", "label": "Gear lever up", "state": "ok"}],
  "missing": [], "problems": []
}
```

### PUT /api/simtest

Stores the user's judgement: `ok`, `bad`, or `null` to take it back. Returns the same as GET, or status 404 for an unknown step and 409
without an aircraft.

```json
{"step": "gear", "answer": "bad", "note": "stays Down"}
```

### DELETE /api/simtest

Clears the results of the current aircraft. Returns the same as GET.

### GET /api/simtest/report

Returns the results of all aircraft as a text file.

## WebSocket

Connect to `ws://<PC address>:8420/ws`. Every message is an object with `type` and `data`. Ignore types you do not
know. The server ignores anything the client sends.

### hello

Sent once, first.

```json
{"type": "hello", "data": {"version": "1.6.0", "mock": false, "away": false, "pc": true, "session": "9f2c…", "device": null}}
```

`pc` is true on the PC itself. Only there, `session` changes at every start and `device` is the connected device.

### device

Sent when a device was connected or cut off: `{"type": "device", "data": {"device": {"name": "iPhone", "since": 1798211000}}}`, with `null` after a disconnect.

### units

Sent after `hello` and when the units change. Only text for people is converted: `advice`, `alert`, checklists and the
decoded weather. All numbers keep the unit in their name.

```json
{"type": "units", "data": {"weight": "kg", "distance": "nm", "temperature": "c", "pressure": "hpa"}}
```

### status

Sent after `hello` and on every change.

```json
{"type": "status", "data": {"status": "live"}}
```

| Status | Meaning |
| --- | --- |
| `waiting` | MSFS is not running |
| `loading` | Connected, but no data is arriving |
| `menu` | Connected, but no flight is active |
| `paused` | The simulator is paused |
| `live` | Data is live |

### telemetry

Sent 5 to 30 times per second while data arrives. Slow clients skip samples. Any field can be `null` if MSFS does not
provide it.

```json
{
  "type": "telemetry",
  "data": {
    "aircraft": "Airbus A320 Neo SkyDeck Mock",
    "lat": 46.332339,
    "lon": 6.271906,
    "alt_msl_ft": 4077.3,
    "alt_agl_ft": 2666.0,
    "on_ground": false,
    "ias_kt": 180.0,
    "tas_kt": 192.1,
    "mach": 0.295,
    "gs_kt": 177.4,
    "vs_fpm": -986.0,
    "hdg_mag_deg": 228.1,
    "hdg_true_deg": 231.1,
    "pitch_deg": 2.4,
    "bank_deg": 0.0,
    "g_force": 1.0,
    "touchdown_fpm": 0.0,
    "stall_warning": false,
    "overspeed_warning": false,
    "gear_retractable": true,
    "gear_down": false,
    "gear_pct": 0.0,
    "flaps_index": 2,
    "flaps_max": 4,
    "parking_brake": false,
    "engine_running": true,
    "ap_master": true,
    "ap_autothrottle": true,
    "ap_heading": false,
    "ap_nav": false,
    "ap_approach": true,
    "ap_altitude": false,
    "ap_heading_target_deg": 228.0,
    "ap_altitude_target_ft": 4000.0,
    "ap_speed_target_kt": 160.0,
    "light_landing": true,
    "light_taxi": false,
    "light_strobe": true,
    "light_beacon": true,
    "light_nav": true,
    "fuel_kg": 5046.9,
    "fuel_pct": 26.5,
    "wind_dir_deg": 253.0,
    "wind_kt": 15.8,
    "headwind_kt": 14.7,
    "crosswind_kt": 5.9,
    "oat_c": 6.9,
    "sim_rate": 1.0,
    "time_utc_s": 37670,
    "time_local_s": 44870,
    "com1_active_mhz": 118.1,
    "com1_standby_mhz": 121.5,
    "nav1_active_mhz": 110.9,
    "nav1_standby_mhz": 115.75,
    "squawk": 1000,
    "aoa_deg": 2.0,
    "afterburner": false,
    "stall_landing_kt": 104.0
  }
}
```

Suffixes give the unit: `_ft`, `_kt`, `_fpm`, `_deg`, `_kg`, `_c` (Celsius), `_pct` (0 to 100), `_s` (seconds). `ap_`
fields describe the autopilot. These fields need more explanation:

| Field | Meaning |
| --- | --- |
| `aircraft` | Aircraft title |
| `lat` | Latitude, degrees |
| `lon` | Longitude, degrees |
| `alt_msl_ft` | True altitude above mean sea level |
| `alt_agl_ft` | Height above ground |
| `vs_fpm` | Positive is climbing |
| `pitch_deg` | Positive is nose up |
| `bank_deg` | Positive is right |
| `touchdown_fpm` | Sink rate of the last touchdown, always positive |
| `gear_down` | Position of the gear lever |
| `gear_pct` | 0 is up, 100 is down |
| `flaps_max` | Highest lever position |
| `engine_running` | Engine 1 |
| `fuel_pct` | Share of tank capacity |
| `wind_dir_deg` | Direction the wind comes from, true |
| `headwind_kt` | Negative is a tailwind |
| `crosswind_kt` | Positive comes from the right |
| `time_utc_s` | Simulator time, seconds since midnight UTC |
| `time_local_s` | Simulator time, seconds since local midnight |

### copilot

Sent every second during a flight. Values that are unknown or make no sense in the current phase are `null`.

```json
{
  "type": "copilot",
  "data": {
    "phase": "descent",
    "flight_id": "f27e309fc52243e5abc96f7bfd87fb98",
    "departure": "LSZH",
    "destination": {"icao": "LSGG", "name": "Geneva International Airport", "city": "Geneva", "lat": 46.2381, "lon": 6.10895, "elevation_ft": 1411.0, "size": "L"},
    "plan_id": "100000001",
    "callsign": "SDK101",
    "operation": {"code": "", "name": "Personal", "rostered": false},
    "next_fix": "SDK06",
    "next_fix_nm": 12.4,
    "air_min": 16,
    "g_max": 1.21,
    "g_min": 0.84,
    "route_done": 0.66,
    "distance_nm": 42.3,
    "ete_min": 7.7,
    "tod_min": null,
    "path_deviation_ft": -278.2,
    "required_vs_fpm": -1804.3,
    "burn_kgh": 1320.0,
    "endurance_min": 234.7,
    "fuel_at_destination_kg": 4995.8,
    "v_speeds": {"v1": 135, "vr": 140},
    "v_speeds_source": "plan",
    "advice": "On the descent path. Descend at 1,800 ft/min to arrive on time."
  }
}
```

`phase` is `parked`, `taxi`, `takeoff`, `climb`, `cruise`, `descent`, `approach`, `landed` or `null`. `plan_id` changes when another plan
is loaded. `next_fix` is `null` on the ground, without a plan and away from its route. `route_done` is the finished share
of the trip from 0 to 1. `departure` comes from the plan if SkyDeck joined the flight in the air.

### update

Sent when the automatic check, at start and then once a day, finds a newer version. During a flight it waits until you have
parked, and each version is sent once per start of SkyDeck. Pages on the PC then ask [GET /api/update](#get-apiupdate).

```json
{"type": "update", "data": {"version": "1.7.0"}}
```

### simtest

Sent when a result of the [test in the simulator](#get-apisimtest) changes. `data` is the same object as in the REST answer.

### voice

Sent after connecting and on every change. `state` is `off`, `starting` or `listening`. `turn` counts the answers. The PC speaks them
itself, so browsers only show them.

```json
{"type": "voice", "data": {"state": "listening", "error": null, "heard": "gear up", "reply": "Gear up.", "turn": 4}}
```

### checklist

Sent after connecting and on every change. `id`, `name` and `current` are `null` until an aircraft is loaded. `auto`
marks items that the simulator shows as done. `when` is `before_start`, `taxi_out`, `takeoff`, `climb`, `cruise`,
`descent`, `approach`, `taxi_in` or `shutdown`.

```json
{
  "type": "checklist",
  "data": {
    "id": "airbus", "name": "Airbus A318 to A380", "aircraft": "Airbus A320 Neo Asobo", "current": 0,
    "lists": [{
      "title": "Cockpit preparation", "when": "before_start", "complete": false,
      "items": [{"item": "Parking brake", "action": "Set", "done": true, "auto": true}]
    }],
    "available": [{"id": "airbus", "name": "Airbus A318 to A380"}],
    "errors": []
  }
}
```

### alert

Sent when the co-pilot has something to say. `level` is `callout`, `info`, `caution` or `warning`. `say` is worded for
speech.

```json
{"type": "alert", "data": {"id": "gear", "level": "warning", "text": "Gear not down", "say": "Too low, gear"}}
```

### landing

Sent about 4 seconds after touchdown.

```json
{"type": "landing", "data": {"fpm": 160, "g_force": 1.08, "pitch_deg": 5.3, "bank_deg": 0.0, "ias_kt": 138.0, "gs_kt": 132.3, "headwind_kt": 8.9, "crosswind_kt": 3.3, "bounces": 0, "score": 81, "label": "Smooth", "airport": "LSGG"}}
```
