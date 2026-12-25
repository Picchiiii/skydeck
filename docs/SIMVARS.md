# SimVars and events

The names live in [`simvars.toml`](../skydeck/data/simvars.toml) and [`events.toml`](../skydeck/data/events.toml). A test
checks that this page lists all of them.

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
| `light_landing` | `LIGHT LANDING` | bool | Landing lights |
| `light_taxi` | `LIGHT TAXI` | bool | Taxi lights |
| `light_strobe` | `LIGHT STROBE` | bool | Strobe lights |
| `light_beacon` | `LIGHT BEACON` | bool | Beacon |
| `light_nav` | `LIGHT NAV` | bool | Navigation lights |
| `fuel_weight` | `FUEL TOTAL QUANTITY WEIGHT` | pounds | Fuel remaining (converted to kg) |
| `fuel_quantity` | `FUEL TOTAL QUANTITY` | gallons | Fuel percentage |
| `fuel_capacity` | `FUEL TOTAL CAPACITY` | gallons | Fuel percentage |
| `wind_direction` | `AMBIENT WIND DIRECTION` | degrees | Direction the wind blows from, true |
| `wind_speed` | `AMBIENT WIND VELOCITY` | knots | Wind speed |
| `oat` | `AMBIENT TEMPERATURE` | celsius | Outside air temperature |
| `sim_rate` | `SIMULATION RATE` | number | Time acceleration |
| `time_utc` | `ZULU TIME` | seconds | Simulator UTC clock, seconds since midnight |
| `time_local` | `LOCAL TIME` | seconds | Simulator local clock, seconds since midnight |
| `com1_active` | `COM ACTIVE FREQUENCY:1` | MHz | Active frequency of the first radio |
| `com1_standby` | `COM STANDBY FREQUENCY:1` | MHz | Standby frequency of the first radio |
| `nav1_active` | `NAV ACTIVE FREQUENCY:1` | MHz | Active frequency of the first navigation receiver |
| `nav1_standby` | `NAV STANDBY FREQUENCY:1` | MHz | Standby frequency of the first navigation receiver |
| `transponder` | `TRANSPONDER CODE:1` | Bco16 | Transponder code; each hexadecimal digit is one digit of the code |
| `angle_of_attack` | `INCIDENCE ALPHA` | degrees | Angle of attack in the fighter panel |
| `afterburner` | `TURB ENG AFTERBURNER:1` | bool | Afterburner of the first engine |
| `stall_speed_landing` | `DESIGN SPEED VS0` | knots | Stall speed with full flaps, for the estimated landing distance |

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

SkyDeck sends these when someone uses the [remote controls](USER_GUIDE.md#controls). The names come from the
[MSFS SDK](https://docs.flightsimulator.com/html/Programming_Tools/Event_IDs/Event_IDs.htm).

| Command | Event | Effect |
| --- | --- | --- |
| `gear_up` | `GEAR_UP` | Gear lever up |
| `gear_down` | `GEAR_DOWN` | Gear lever down |
| `flaps_more` | `FLAPS_INCR` | Flaps one step out |
| `flaps_less` | `FLAPS_DECR` | Flaps one step in |
| `parking_brake_on` | `PARKING_BRAKE_SET` with 1 | Parking brake set |
| `parking_brake_off` | `PARKING_BRAKE_SET` with 0 | Parking brake released |
| `light_landing_on` | `LANDING_LIGHTS_ON` | Landing lights on |
| `light_landing_off` | `LANDING_LIGHTS_OFF` | Landing lights off |
| `light_taxi_on` | `TAXI_LIGHTS_ON` | Taxi lights on |
| `light_taxi_off` | `TAXI_LIGHTS_OFF` | Taxi lights off |
| `light_strobe_on` | `STROBES_ON` | Strobe lights on |
| `light_strobe_off` | `STROBES_OFF` | Strobe lights off |
| `light_beacon_on` | `BEACON_LIGHTS_ON` | Beacon on |
| `light_beacon_off` | `BEACON_LIGHTS_OFF` | Beacon off |
| `light_nav_on` | `NAV_LIGHTS_ON` | Navigation lights on |
| `light_nav_off` | `NAV_LIGHTS_OFF` | Navigation lights off |
| `ap_on` | `AUTOPILOT_ON` | Autopilot on |
| `ap_off` | `AUTOPILOT_OFF` | Autopilot off |
| `ap_heading_mode` | `AP_HDG_HOLD_ON` | Follow the selected heading |
| `ap_nav_mode` | `AP_NAV1_HOLD_ON` | Follow the navigation route |
| `ap_approach_mode` | `AP_APR_HOLD_ON` | Approach mode |
| `ap_heading` | `HEADING_BUG_SET` | Selected heading, degrees |
| `ap_altitude` | `AP_ALT_VAR_SET_ENGLISH` | Selected altitude, feet |
| `ap_speed` | `AP_SPD_VAR_SET` | Selected speed, knots |
| `com1_standby` | `COM_STBY_RADIO_SET_HZ` | Standby frequency of the first radio |
| `com1_swap` | `COM1_RADIO_SWAP` | Swap the frequencies of the first radio |
| `nav1_standby` | `NAV1_STBY_SET_HZ` | Standby frequency of the first navigation receiver |
| `nav1_swap` | `NAV1_RADIO_SWAP` | Swap the frequencies of the first navigation receiver |
| `squawk` | `XPNDR_SET` | Transponder code |
| `pause` | `PAUSE_ON` | Pause the simulator |
| `resume` | `PAUSE_OFF` | Continue the simulator |

The FlyByWire A32NX has its own events for the autopilot, from
[its documentation](https://github.com/flybywiresim/aircraft/blob/master/fbw-a32nx/docs/a320-events.md):

| Command | Event |
| --- | --- |
| `ap_on` | `A32NX.FCU_AP_1_PUSH` |
| `ap_off` | `A32NX.FCU_AP_DISCONNECT_PUSH` |
| `ap_heading_mode` | `A32NX.FCU_HDG_PULL` |
| `ap_nav_mode` | `A32NX.FCU_HDG_PUSH` |
| `ap_approach_mode` | `A32NX.FCU_APPR_PUSH` |
| `ap_heading` | `A32NX.FCU_HDG_SET` |
| `ap_altitude` | `A32NX.FCU_ALT_SET` |
| `ap_speed` | `A32NX.FCU_SPD_SET` |

No events are known for the Fenix A320, so it gets the standard ones, which it may ignore.
