# SimVars and events

The names live in [`simvars.toml`](../skydeck/data/simvars.toml). A test checks that this page lists all of them.

## Variables

| Key | SimVar | Unit | Used for |
| --- | --- | --- | --- |
| `title` | `TITLE` | string | Aircraft name; selects the aircraft profile |
| `latitude` | `PLANE LATITUDE` | degrees | Position |
| `longitude` | `PLANE LONGITUDE` | degrees | Position |
| `altitude_msl` | `PLANE ALTITUDE` | feet | Altitude above mean sea level |
| `altitude_agl` | `PLANE ALT ABOVE GROUND` | feet | Height above ground; also selects the high polling rate near touchdown |
| `on_ground` | `SIM ON GROUND` | bool | Ground/air state |
| `ias` | `AIRSPEED INDICATED` | knots | Indicated airspeed |
| `tas` | `AIRSPEED TRUE` | knots | True airspeed |
| `mach` | `AIRSPEED MACH` | mach | Mach number |
| `ground_speed` | `GROUND VELOCITY` | knots | Ground speed |
| `vertical_speed` | `VERTICAL SPEED` | feet per minute | Vertical speed |
| `heading_magnetic` | `PLANE HEADING DEGREES MAGNETIC` | degrees | Displayed heading |
| `heading_true` | `PLANE HEADING DEGREES TRUE` | degrees | Relative wind; aircraft rotation on the map |
| `pitch` | `PLANE PITCH DEGREES` | degrees | Pitch (the sim reports nose up as negative) |
| `bank` | `PLANE BANK DEGREES` | degrees | Bank (the sim reports right as negative) |
| `g_force` | `G FORCE` | gforce | Load factor |
| `touchdown_velocity` | `PLANE TOUCHDOWN NORMAL VELOCITY` | feet per second | Sink rate of the last touchdown |
| `stall_warning` | `STALL WARNING` | bool | Stall alert |
| `overspeed_warning` | `OVERSPEED WARNING` | bool | Overspeed alert |
| `gear_retractable` | `IS GEAR RETRACTABLE` | bool | Hides gear transit on fixed-gear aircraft |
| `gear_handle` | `GEAR HANDLE POSITION` | bool | Gear lever down |
| `gear_extended` | `GEAR TOTAL PCT EXTENDED` | percent over 100 | Gear extension, 0 to 1 |
| `flaps_index` | `FLAPS HANDLE INDEX` | number | Flap lever detent |
| `flaps_positions` | `FLAPS NUM HANDLE POSITIONS` | number | Number of flap detents, not counting zero |
| `parking_brake` | `BRAKE PARKING POSITION` | bool | Parking brake |
| `engine_running` | `GENERAL ENG COMBUSTION:1` | bool | Engine 1 running |
| `ap_master` | `AUTOPILOT MASTER` | bool | Autopilot engaged |
| `ap_autothrottle` | `AUTOPILOT THROTTLE ARM` | bool | Autothrottle armed |
| `ap_heading_hold` | `AUTOPILOT HEADING LOCK` | bool | Heading mode |
| `ap_nav_hold` | `AUTOPILOT NAV1 LOCK` | bool | NAV mode |
| `ap_approach_hold` | `AUTOPILOT APPROACH HOLD` | bool | Approach mode |
| `ap_altitude_hold` | `AUTOPILOT ALTITUDE LOCK` | bool | Altitude mode |
| `ap_heading_target` | `AUTOPILOT HEADING LOCK DIR` | degrees | Selected heading |
| `ap_altitude_target` | `AUTOPILOT ALTITUDE LOCK VAR` | feet | Selected altitude |
| `ap_speed_target` | `AUTOPILOT AIRSPEED HOLD VAR` | knots | Selected speed |
| `fuel_weight` | `FUEL TOTAL QUANTITY WEIGHT` | pounds | Fuel remaining (converted to kg) |
| `fuel_quantity` | `FUEL TOTAL QUANTITY` | gallons | Fuel percentage |
| `fuel_capacity` | `FUEL TOTAL CAPACITY` | gallons | Fuel percentage |
| `wind_direction` | `AMBIENT WIND DIRECTION` | degrees | Direction the wind blows from, true |
| `wind_speed` | `AMBIENT WIND VELOCITY` | knots | Wind speed |
| `oat` | `AMBIENT TEMPERATURE` | celsius | Outside air temperature |
| `sim_rate` | `SIMULATION RATE` | number | Time acceleration |
| `time_utc` | `ZULU TIME` | seconds | Simulator UTC clock, seconds since midnight |
| `time_local` | `LOCAL TIME` | seconds | Simulator local clock, seconds since midnight |

## Aircraft overrides

**FlyByWire A32NX** (`fbw_a32nx.toml`)

| Key | Variable |
| --- | --- |
| `ap_master` | `L:A32NX_AUTOPILOT_ACTIVE` |
| `ap_autothrottle` | `L:A32NX_AUTOTHRUST_STATUS` |
| `flaps_index` | `L:A32NX_FLAPS_HANDLE_INDEX` |
| `parking_brake` | `L:A32NX_PARK_BRAKE_LEVER_POS` |

The names come from [FlyByWire's documentation](https://github.com/flybywiresim/aircraft/blob/master/fbw-a32nx/docs/a320-simvars.md),
which marks the autopilot and autothrust variables as deprecated. They may need replacing after an A32NX update.

**Fenix A320** has a profile but no overrides yet. To add them, load the aircraft, look up the variable names in
the MSFS developer mode, check that each one changes when you move the control, and add it to `fenix_a320.toml` as
described under [aircraft profiles](CONFIGURATION.md#aircraft-profiles).

## System events

| Event | Used for |
| --- | --- |
| `Sim` | Whether a flight is active or the user is in the menu |
| `Pause_EX1` | Whether the simulator is paused. Any value other than 0 counts as paused |

## Control events

None yet. Remote controls arrive in 0.5.0.
