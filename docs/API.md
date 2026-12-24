# API

Base address: `http://<PC address>:8420`. All responses are JSON. Requests from outside the local network, or with a
foreign `Host` or `Origin` header, get status 403. An interactive page is at `/api/docs`.

## REST

### GET /api/version

```json
{"name": "SkyDeck", "version": "0.1.0"}
```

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

## WebSocket

Connect to `ws://<PC address>:8420/ws`. Every message is an object with `type` and `data`. Ignore types you do not
know. The server ignores anything the client sends.

### hello

Sent once, first.

```json
{"type": "hello", "data": {"version": "0.1.0", "mock": false}}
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
    "lat": 46.33234,
    "lon": 6.271909,
    "alt_msl_ft": 3954.7,
    "alt_agl_ft": 2543.4,
    "on_ground": false,
    "ias_kt": 180.0,
    "tas_kt": 191.7,
    "mach": 0.294,
    "gs_kt": 176.2,
    "vs_fpm": -934.0,
    "hdg_mag_deg": 228.1,
    "hdg_true_deg": 231.1,
    "pitch_deg": 2.5,
    "bank_deg": 0.0,
    "g_force": 1.0,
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
    "fuel_kg": 5056.0,
    "fuel_pct": 26.5,
    "wind_dir_deg": 252.8,
    "wind_kt": 16.7,
    "headwind_kt": 15.5,
    "crosswind_kt": 6.2,
    "oat_c": 7.2,
    "sim_rate": 1.0,
    "time_utc_s": 37676,
    "time_local_s": 44876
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
