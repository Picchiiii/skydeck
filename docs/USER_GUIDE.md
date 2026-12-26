# User guide

SkyDeck has six views: **Flight**, **Roster**, **Briefing**, **Checklist**, **Map** and **Logbook**. **Settings** are behind the
button at the top right. The co-pilot strip at the top stays visible in every view. The pictures show a simulated flight.

![Flight view on a laptop](images/flight-laptop.webp)

## Before each flight

1. Generate your flight in SimBrief. SkyDeck loads it within 2 minutes while you are parked, or at once with **Import
   latest plan** on **Briefing**. Without SimBrief, enter a plan by hand there, or just choose a destination on **Map**.
2. If the plan has no takeoff speeds, enter V1 and rotate speed in **Settings**. SkyDeck remembers them for each aircraft and shows
   which ones it uses. For the Cessna 152 and 172 it knows the usual rotate speed.
3. Turn **Voice** on for the device that should speak.

Everything else happens by itself.

## Briefing

![Briefing with the plan and the weather at both airports](images/briefing-laptop.webp)

Enter your SimBrief username or pilot ID once and tap **Import latest plan**. From then on, new plans load by themselves
while you are parked, if they are less than a day old. A removed or completed plan does not come back by itself.

A plan sets the destination, the route on the map, the fuel reserves and the takeoff speeds. SimBrief includes takeoff
speeds only if runway analysis is on when you generate the flight. Speeds you type in after the import replace them. A
plan is used only for a flight that starts at its departure airport.

The weather covers departure, destination and alternate. Amber text marks difficult conditions: visibility below 1.5 km,
clouds below 500 ft, thunderstorms, icing or snow, gusts of 25 kt or more, 20 kt of crosswind or 10 kt of tailwind on
the planned runway. In the forecast, the periods that cover your arrival are highlighted. **Original reports** shows the
METAR and TAF as published.

**Runways for landing** lists up to four runways for the destination and the alternate, the best choice for the wind, your plan and the length in green, and always the
one in your plan. The length counts from the landing threshold. The distance your aircraft needs is an estimate from its stall speed, with
medium braking, the wind and a margin of 15%. It is longer on wet or snowy runways. It does not know your weight or your
aircraft's tables, so treat it as a hint. Real airports choose runways for other reasons too, such as noise.

This is real-world weather. It matches the simulator only if MSFS uses live weather.

## Controls

<img src="images/controls-phone.webp" width="280" alt="Controls on a phone">

Use your phone to move the gear, flaps, lights, parking brake and autopilot, to tune the radios, and to pause the simulator.

1. On the PC, open `http://localhost:8420`, then **Settings**, and set a PIN under **Remote controls**. Do not use one
   that protects something important.
2. On the phone, tap **Controls** in the Flight view and enter the PIN. It stays unlocked for 12 hours, or until you tap
   **Lock controls** or restart SkyDeck.

Green buttons and switches show what the aircraft reports as on, and amber ones wait for a second tap or an answer. Gear, parking brake and switching the autopilot off need a second
tap. For heading, altitude and speed, choose a value with **−** and **+** or type it, then tap **Set**.

Under **Radios**, type a frequency and tap **Set** to put it on standby, then **Swap** to use it. This covers the first radio, the first
navigation receiver and the transponder code. Airliner add-ons with their own radio panels may ignore it.

SkyDeck refuses some commands: gear up on the ground, the parking brake while moving, and everything but **Continue**
while the simulator is paused.

"Sent, but the aircraft did not confirm it" means that SkyDeck sent the command but did not see the change. Look at the
cockpit: many add-ons ignore standard commands or do not report their state.

| Aircraft | What to expect |
| --- | --- |
| Default aircraft | Uses the standard commands |
| FlyByWire A32NX | Uses its own autopilot commands: **Heading** pulls the heading knob, **Route** pushes it. **Approach** acts like the APPR button, so a second tap can switch it off |
| Fenix A320 | Many commands may do nothing, because its own are not known |
| Fighter jets | Uses the standard commands |

No aircraft has been tested in the simulator yet. Try each control on the ground first.

## Talk to the co-pilot

Say what you want, and the co-pilot does it and answers aloud:

> "Gear up." – "Gear up."\
> "Landing checklist, please." – "Landing checklist. Landing gear?" – "Checked." – "Flaps?"

1. Set a PIN under **Settings**, as for the controls, and connect a microphone to the PC. A headset works best.
2. Tap **Talk** in the Flight view. The first time on a device it asks for the PIN. The co-pilot says that it is listening.
3. Tap the green button again, or say "stop listening", to turn the microphone off. It is also off after each start of SkyDeck.

| Say | For |
| --- | --- |
| Gear up, gear down | Landing gear |
| Flaps out, flaps in, flaps up, flaps full | Flaps by one step or all the way. "Flaps one" to "flaps four" work with Airbus levers |
| Landing lights on, strobe lights off | Also taxi, beacon and navigation lights |
| Set parking brake, release parking brake | Parking brake |
| Autopilot on, autopilot off, heading mode, follow the route, arm the approach | Autopilot |
| Set heading two seven zero, set speed two five zero | Heading and speed |
| Set altitude five thousand, set flight level three five zero | Altitude |
| Set com one two one decimal five, swap com, set nav one one zero decimal nine, set squawk two two zero one | Radios and transponder |
| Before takeoff checklist, landing checklist, next checklist | Starts a checklist by its name, or the open one |
| Checked, set, done, on, off | Answers a checklist item. Also: skip, say again, stop checklist |
| What's our altitude, speed, heading, fuel, wind | Flight data |
| When do we land, when do we descend, next waypoint, what's the weather, which runway, what should I do | The trip |
| Pause the simulator, continue the simulator | Pause |
| Radio check, say again, stop listening | The co-pilot itself |

You can add "please", or "co-pilot" at the start. Other sentences are ignored.

- The same rules as on the Controls page apply: "Unable. The gear stays down on the ground."
- If the co-pilot is not sure what you said, it asks first. Answer "affirm" or "negative".
- In a checklist it waits for you. If the simulator shows an item as done, it goes on by itself. If you answer but the simulator does
  not show it, the co-pilot tells you.
- If it reacts to other people or to loudspeakers, turn on **Only react after “co-pilot”** in **Settings**. There you can also choose
  between American and British English. Try both if it often misunderstands you.

Windows recognises the words on your PC. Nothing is recorded or sent anywhere. This was tested with computer voices only, not yet with
real ones.

## Checklist

<img src="images/checklist-phone.webp" width="280" alt="Checklist on a phone">

SkyDeck picks the checklist from the aircraft's title and opens the right list as the flight moves on: cockpit
preparation when parked, landing on the approach, and so on. Tap an item to tick it. When a list is finished, the next
one opens. All devices show the same ticks.

Items marked **Seen in the simulator** are ticked automatically, for example gear, flaps and parking brake. They clear
again if you move the switch back before the list is finished. SkyDeck cannot see most other switches, so those are
yours to tick.

Speeds, flaps, flex temperature and fuel appear if your flight plan has them. With **Voice** on, SkyDeck reads the
next item aloud while this page is open; alerts always come first.

- Tap a name in the top row to open another list. It stays open until the next part of the flight begins.
- **Start over** clears all ticks. This also happens by itself when you load a flight or taxi out again after parking.
- **Checklist for this aircraft** changes the choice, and SkyDeck remembers it.

The lists are shortened for simulation and written from general procedures, not taken from the aircraft makers or your
airline. To use your airline's own, see [how to write checklists](CONFIGURATION.md#checklists).

| Checklist | Used for |
| --- | --- |
| Airbus | A318 to A380, with the FlyByWire A32NX and Fenix A320 |
| Boeing 737 | All 737s from the -600 on |
| Boeing 747, 767, 777, 787 | Larger Boeings |
| Cessna 172 | Skyhawk, classic and G1000 |
| Fighter jet | F/A-18, F-16, F-35 and others |
| Any other aircraft | Everything else |

For the Fenix A320, flaps and parking brake are not ticked automatically, because their values are not confirmed.

## Roster

<img src="images/roster-phone.webp" width="280" alt="Roster on a phone">

The **Roster** page lists the flights you want to fly, for a virtual airline or for yourself.

- **Make a roster** creates connected flights that start and end at your base. For IndiGo and Air India it picks from their typical
  destinations. It is not their real schedule. For others it picks large airports in range. **Undo** removes the new flights again.
- **Add one flight** is for a flight you already know, for example one you booked in vAMSYS.
- **Plan in SimBrief** opens SimBrief with the next flight filled in. After you generate the plan there, SkyDeck imports it while you are
  parked. **Use as flight plan** sets a direct plan without SimBrief.

A landing ticks off the flight with the same departure and destination, if it is planned within 7 days of today. You can also tick
flights yourself. Flight times are rough airliner estimates.

## Virtual airlines

SkyDeck shows for every flight who it counts for: IndiGo Virtual, Air India Virtual or personal. It decides in this order:

1. Your choice under **Flown for**, on the page of the flight in the logbook
2. The roster entry that the flight ticked off
3. The airline code in the flight plan, for example IGO or AIC

The Flight view shows it above the route, and the buttons at the top of the logbook filter by it. Add other virtual airlines
under **Settings**.

SkyDeck does not know your bookings and does not send anything to your airline. Keep using its own tracking software, such as
the one of vAMSYS; both can run at the same time.

## Co-pilot

The strip shows the phase of flight and the most useful advice, for example "1,200 ft above the descent path. Descend
at 2,100 ft/min to arrive on time." Alerts take its place for a few seconds: blue for information, amber for caution
and red for a warning.

Tap **Voice off** to turn speech on. Each device has its own switch, so only one needs to speak. After reloading the
page, browsers stay silent until you tap it once; the button then says **Tap for voice**. For sound from the PC itself,
turn voice on in the browser there and leave the page open behind MSFS.

| Alert | When |
| --- | --- |
| V1, Rotate | At the speeds from the plan, your settings or the aircraft profile, during the takeoff roll |
| 1,000 to 10 ft | At 1000, 500, 100, 50, 40, 30, 20 and 10 ft above the ground, when descending |
| Top of descent | 2 minutes before, and at the point where a 3:1 descent reaches the destination |
| Gear | Gear up below 1,000 ft while descending |
| Sink rate | Descending faster than 1,000 ft/min plus your height, for example 1,500 ft/min at 500 ft |
| Stall, Overspeed | When the aircraft's own warning is active |
| Bank angle | Above the limit in Settings, normally 35° |
| Over 250 kt | Above 255 kt below 10,000 ft for 4 seconds |
| Low fuel | Below your reserve or the final reserve of the plan, whichever is higher. Without either, below 8% |
| Bingo fuel | Below the bingo fuel you set for this aircraft in Settings |
| G-force | Above the limit in Settings, normally 7 g |
| Arrival below reserve | In cruise, when the fuel on arrival will be below your reserve, or below the plan's final reserve plus the fuel to the alternate |
| Parking brake | Set while moving |
| New SimBrief plan | When a plan was loaded automatically |
| Arrival weather | Once, 10 minutes before the top of descent or when the descent starts |

The top of descent uses the distance along the planned route and the airport's elevation. Without a plan it uses the
direct distance, so with detours you can start down a little later. For aerobatics or fighter jets, switch off Bank angle and Over 250 kt in Settings.

## Cabin announcements

On flights for a virtual airline, SkyDeck speaks to the passengers: welcome, safety, after takeoff, cruise with the arrival time,
descent, seats for landing, arrival and goodbye. The welcome comes after 45 seconds at the stand with a destination set. You hear them on
devices with **Voice** turned on. Alerts and height callouts interrupt them. Under **Settings**, **Cabin announcements** choose between
virtual airline flights, all flights and none. The texts are SkyDeck's own, not those of the real airlines.

## Fighter jets

The **Fighter** panel appears in the Flight view with a fighter jet: current, highest and lowest G of the flight, angle of attack, Mach,
afterburner and how long the fuel lasts. It belongs to the fighter checklist, so choosing that checklist shows the panel for any aircraft.

Set your **Bingo fuel** under **Settings**, **Limits**, to be told when it is time to fly home. You may want to switch off the
alerts for bank angle and 250 kt.

## Flight display

<img src="images/flight-phone.webp" width="280" alt="Flight display during an approach">

In the Flight view, the upper part (the left part in landscape) works like an aircraft's primary flight display. The blue and
brown background is the horizon and moves with the aircraft. The yellow symbol is your aircraft: above the
horizon line means nose up. The scale lines are 5 degrees apart. The yellow triangle on the arc shows the bank angle, with marks
at 10, 20, 30 and 40 degrees. The sky changes with the local time in the simulator: dawn, day, dusk and night.

Speed is on the left, altitude on the right and heading at the bottom. The scales move behind the boxed current value.

| Value | Meaning |
| --- | --- |
| Blue number, top left | Speed selected on the autopilot, in knots |
| Box on the left | Indicated airspeed, the speed shown in the cockpit |
| GS | Ground speed: speed over the ground, in knots |
| Mach | Speed relative to the speed of sound |
| Blue number, top right | Altitude selected on the autopilot, in feet |
| Box on the right | Altitude: true height above mean sea level. It can differ from the cockpit altimeter, which depends on the pressure setting |
| AGL | Height above the terrain, in feet |
| V/S | Vertical speed in feet per minute, rounded to 10. Plus is climbing |
| Box at the bottom | Magnetic heading |
| Pitch | Nose angle. Plus is up |
| Bank | Roll angle, L or R |

Green labels at the top show engaged autopilot modes: **AP** autopilot, **A/THR** autothrottle, **HDG**
heading, **NAV** navigation, **APPR** approach, **ALT** altitude hold. Inactive modes are hidden.

## Systems

| Value | Meaning |
| --- | --- |
| Fuel | Fuel on board in the chosen [unit](CONFIGURATION.md#settings-page), and as a share of tank capacity |
| Wind | Direction the wind comes from (true) and its speed. The arrow shows where it blows relative to the aircraft; up is ahead |
| Head / Tail, left / right | Headwind or tailwind, and the side the crosswind comes from |
| Gear | Up, Moving, Down, or Fixed |
| Flaps | Lever position, for example "2 of 4" |
| Parking brake | Set or Released |
| G-force | Load on the aircraft. 1.00 is normal |
| Outside air | Outside temperature |
| Sim rate | Time acceleration. 1× is normal |
| UTC, Local time | UTC and local time inside MSFS, not on your device |

Amber marks something to notice: parking brake set, gear moving, or sim rate other than 1×. A dash means the
simulator did not provide the value.

## Trip

| Value | Meaning |
| --- | --- |
| Line with the aircraft | Departure and destination, and how much of the trip is done. The departure is detected automatically, or comes from the plan if SkyDeck started during the flight |
| Next | Next point of the planned route, and the distance to it |
| Distance, Time to go | Distance along the planned route, or direct without one, and time at the current ground speed |
| Descent in | Time to the top of descent, in cruise |
| Descent path | Height above or below a 3:1 descent to the destination |
| Burn, under Fuel | Average of the last 2 minutes |
| Fuel on arrival | Expected at the current burn. In a descent it is too low if you still have to level off with power, and too high in a long idle descent |
| Lasts, under Fuel | Time until empty at the current burn |

## Map

<img src="images/map-phone.webp" width="280" alt="Map with the planned route">

The orange line is your path and the blue line with dots is the planned route. Without a plan, or
after you choose another destination, a dashed blue line leads straight there. Drag the map to look around,
and tap **Follow aircraft** at the bottom right to return. Clear the search field to remove the destination. Map images need internet.

## Landing result

<img src="images/landing-phone.webp" width="280" alt="Card with the landing result">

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

![Logbook with totals, career and landing trends](images/logbook-laptop.webp)

Flights are saved from the initial climb until you park with the parking brake set or the engine off. If MSFS crashes,
the flight up to that point is kept. A pause does not count as flying time. **Download as CSV** exports all flights.
Simulated flights have a separate logbook. On the Map page, **My routes** draws every route you have flown.

**Career** shows your rank, which follows your hours in the air, your streak and your achievements. The buttons at the top switch between all
flights, each virtual airline and personal flights, and every one has its own career. Only flights that ended with parking count. The ranks are SkyDeck's own
and nothing is reported to an airline.

**Landing trends** shows your last 40 landings by touchdown rate, score or approach, for one aircraft or airport if you like. The line is the average
of 5 landings. **Averages** compares your aircraft and airports.

Tap a flight to open it:

- **Replay** shows the flight on the map and the flight display. Drag along the altitude profile, or jump to takeoff, cruise, approach
  or touchdown. The co-pilot keeps watching your live flight meanwhile.
- **Final approach** checks the last 1,000 ft, see below.
- **Make a picture** draws the flight for sharing: route, altitude, times, fuel and landing score. It stays on your device until you share
  it. The **Share** button needs HTTPS or the PC itself; **Save picture** always works.
- **Copy report** copies times, fuel and landing rate as text.
- **Google Earth (KML)** and **GPX track** download the flight.

![Replay with map, flight display and altitude profile](images/replay-laptop.webp)

Flights from before version 0.7.0 have no recording. A long-haul flight takes about 0.2 MB.

| Approach check | Limit |
| --- | --- |
| Gear and flaps | Gear down, flaps not up |
| Sink rate | 1,000 ft/min |
| Bank angle | 15° |
| Speed | 20 kt above the speed at 50 ft |

"Stable from 1,000 ft" means that every limit was kept from there down to 50 ft. These are common airline rules, simplified.
Some airports need steeper or curved approaches, and fighters fly differently.

## Backup

On each day you use SkyDeck, it copies logbook, roster and settings to `%LOCALAPPDATA%\SkyDeck\backups` and keeps the last 10 copies.
**Save a backup** under **Settings**, **Backup** downloads the same as one file, for example to move to a new PC.

To restore, open the settings on the PC that runs SkyDeck and choose an automatic backup or a file. This replaces everything in the
logbook, roster and settings. The state from before is kept as a backup too, so you can go back. Your PIN, the flight plan and the test results are
not part of a backup.

## Updates

When a new version is out, the page on the PC says so, with what is new. SkyDeck looks at each start and once a day while it stays
open. During a flight the offer waits until you have parked. After **Later**, it asks again only when SkyDeck starts anew. **Download** fetches the new `SkyDeck.exe` and checks
that it is exactly the published file. **Restart into it** then closes SkyDeck and starts the new version in its place, with the same
options; the page reconnects by itself. **Open its folder** shows the file instead. Logbook and settings stay as they are, because they
are kept apart from the program. SkyDeck does not restart during a flight. At the next start it deletes the downloads it no longer needs.

The Android app looks for its own updates when it opens, downloads the new app while it shows how far it is, checks it and hands it
to Android. **Cancel** stops the download. Tap **Install** to
finish: Android asks for every app that does not come from a store. The first time, it may ask you to allow installing apps from SkyDeck.

**Check for updates** under **Settings**, **Updates** looks now. Turn off **Automatic updates** there to never be asked. A failed check
or download changes nothing and is not shown, unless you asked.

## Away from home

In the [Android app](SETUP.md#android-app), a yellow bar says when the PC does not answer. Logbook, replays, roster and plan then come from the phone, as
they were at the last connection. The app connects again by itself, or asks
for the new code if SkyDeck was restarted.

With [Tailscale](SETUP.md#10-watch-from-anywhere-optional) you can also watch live from anywhere. The first line then says "away from home",
and the controls are hidden. To use another PC, tap **Connect to another PC** under **Settings**, **This device**.

## Connect a phone

SkyDeck shows a QR code on the PC at each start. **Connect phone** on the Flight page shows it again, or the name of the connected phone, with a
button to disconnect it. The code is new after every scan. One phone can be connected at a time, until you close SkyDeck.

## Test in the simulator

Add-ons differ in what they report. To find out what works in your aircraft, open **Settings**, then **Test in the simulator**, and fly
one short flight:

1. Follow the list. SkyDeck ticks off what it sees moving, such as gear, flaps and lights.
2. For the rest, compare the value on the page with the cockpit and tap **Works** or **Problem**. If you moved something and nothing
   happens on the page, that is a problem too.
3. Use each button on the Controls page once. The test page shows which ones the aircraft confirmed.
4. Tap **Download report**. It covers every aircraft you tested and contains no positions, names or addresses.

Results are kept for each aircraft, so you can continue on another day. **Clear this aircraft** starts again. The report is the best
thing to send along when something does not work.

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

None of this has been confirmed in the simulator yet. The [test in the simulator](#test-in-the-simulator) shows what works on your PC.
