# User guide

SkyDeck 0.1.0 has one screen, the live dashboard. Later versions add more; see the [roadmap](../ROADMAP.md).

## Flight display

The upper part (the left part in landscape) works like an aircraft's primary flight display. The blue and
brown background is the horizon and moves with the aircraft. The yellow symbol is your aircraft: above the
horizon line means nose up. The scale lines are 5 degrees apart.

| Value | Meaning |
| --- | --- |
| Blue number, left | Speed selected on the autopilot, in knots |
| Airspeed | Indicated airspeed, the speed shown in the cockpit |
| Ground speed | Speed over the ground, in knots |
| Mach | Speed relative to the speed of sound |
| Blue number, right | Altitude selected on the autopilot, in feet |
| Altitude | True height above mean sea level. It can differ from the cockpit altimeter, which depends on the pressure setting |
| Above ground | Height above the terrain, in feet |
| Feet per min | Vertical speed, rounded to 10. Plus is climbing |
| Heading | Magnetic heading |
| Pitch | Nose angle. Plus is up |
| Bank | Roll angle, L or R |

Green labels at the top show engaged autopilot modes: **AP** autopilot, **A/THR** autothrottle, **HDG**
heading, **NAV** navigation, **APPR** approach, **ALT** altitude hold. Inactive modes are hidden.

## Systems

| Value | Meaning |
| --- | --- |
| Fuel | Fuel on board in kg, and as a share of tank capacity |
| Wind | Direction the wind comes from (true) and its speed. The arrow shows where it blows relative to the aircraft; up is ahead |
| Head / Tail, left / right | Headwind or tailwind, and the side the crosswind comes from |
| Gear | Up, Moving, Down, or Fixed |
| Flaps | Lever position, for example "2 of 4" |
| Parking brake | Set or Released |
| G-force | Load on the aircraft. 1.00 is normal |
| Outside air | Outside temperature |
| Sim rate | Time acceleration. 1× is normal |
| Time in the simulator | UTC and local time inside MSFS, not on your device |

Amber marks something to notice: parking brake set, gear moving, or sim rate other than 1×. A dash means the
simulator did not provide the value.

## Messages

| Message | What to do |
| --- | --- |
| Can't reach SkyDeck | Check that SkyDeck runs on the PC and that the device is on the same Wi-Fi |
| Waiting for MSFS… | Start MSFS. The page connects by itself |
| Waiting for flight data… | Wait for the flight to load |
| No flight active | Start a flight in MSFS |
| Paused | The simulator is paused; values are frozen |

## Aircraft support

| Aircraft | Status |
| --- | --- |
| Default aircraft | Uses standard variables |
| FlyByWire A32NX | Has a profile for autopilot, autothrust, flaps and parking brake. Needs Sim Update 12 or newer |
| Fenix A320 | Flight data should work. Autopilot labels, flaps and parking brake can be wrong |
| Other add-ons | Flight data should work. Autopilot and system states depend on the add-on |

None of this has been confirmed in the simulator yet; 0.1.0 was tested in mock mode.
