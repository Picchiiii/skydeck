# User guide

SkyDeck has four views: **Flight**, **Map**, **Logbook** and **Settings**. The co-pilot strip above them stays visible
in every view.

## Before each flight

1. On **Map**, search for your destination and choose it. Descent and fuel guidance need it.
2. In **Settings**, enter V1 and rotate speed. SkyDeck remembers them for each aircraft.
3. Turn **Voice** on for the device that should speak.

Everything else happens by itself.

## Co-pilot

The strip shows the phase of flight and the most useful advice, for example "1,200 ft above the descent path. Descend
at 2,100 ft/min to arrive on time." Alerts take its place for a few seconds: blue for information, amber for caution
and red for a warning.

Tap **Voice off** to turn speech on. Each device has its own switch, so only one needs to speak. After reloading the
page, browsers stay silent until you tap it once; the button then says **Tap for voice**. For sound from the PC itself,
turn voice on in the browser there and leave the page open behind MSFS.

| Alert | When |
| --- | --- |
| V1, Rotate | At the speeds you entered, during the takeoff roll |
| 1,000 to 10 ft | At 1000, 500, 100, 50, 40, 30, 20 and 10 ft above the ground, when descending |
| Top of descent | 2 minutes before, and at the point where a 3:1 descent reaches the destination |
| Gear | Gear up below 1,000 ft while descending |
| Sink rate | Descending faster than 1,000 ft/min plus your height, for example 1,500 ft/min at 500 ft |
| Stall, Overspeed | When the aircraft's own warning is active |
| Bank angle | Above the limit in Settings, normally 35° |
| Over 250 kt | Above 255 kt below 10,000 ft for 4 seconds |
| Low fuel | Below your reserve or, if none is set, below 8% |
| Arrival below reserve | In cruise, when the fuel on arrival will be below your reserve |
| Parking brake | Set while moving |

The top of descent uses the direct distance and the airport's elevation. If your route has detours, you can start down a
little later. For aerobatics or fighter jets, switch off Bank angle and Over 250 kt in Settings.

## Flight display

In the Flight view, the upper part (the left part in landscape) works like an aircraft's primary flight display. The blue and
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

## Trip

| Value | Meaning |
| --- | --- |
| Route | Departure, detected automatically, and your destination |
| Distance, Time to go | Direct distance, and time at the current ground speed |
| Descent in | Time to the top of descent, in cruise |
| Descent path | Height above or below a 3:1 descent to the destination |
| Fuel burn | Average of the last 2 minutes |
| Fuel on arrival | Expected at the current burn. In a descent it is too low if you still have to level off with power, and too high in a long idle descent |
| Fuel lasts | Time until empty at the current burn |

## Map

The orange line is your path and the dashed blue line leads straight to the destination. Drag the map to look around,
and tap **Follow aircraft** to return. Clear the search field to remove the destination. Map images need internet.

## Landing result

A card appears a few seconds after touchdown, and the result goes into the logbook. The score starts from the
touchdown rate:

| Touchdown rate | Score | Label |
| --- | --- | --- |
| Up to 100 ft/min | 90 to 100 | Butter |
| Up to 200 | 75 to 90 | Smooth |
| Up to 350 | 55 to 75 | Acceptable |
| Up to 600 | 30 to 55 | Firm |
| More | 0 to 30 | Hard |

Each bounce costs 8 points. Load above 1.5 g and bank above 5° cost points too. The label follows the final score.

## Logbook

Flights are saved from the initial climb until you park with the parking brake set or the engine off. If MSFS crashes,
the flight up to that point is kept. A pause does not count as flying time. **Download as CSV** exports all flights.
Simulated flights have a separate logbook.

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

None of this has been confirmed in the simulator yet; 0.2.0 was tested in mock mode.
