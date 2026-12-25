# Troubleshooting

First run `.\start.bat --check` or `.\SkyDeck.exe --check`. It finds the most common problems. For more detail in the log, start SkyDeck with
`--log-level debug`.

## My phone cannot open the page

Go through these in order:

1. Does <http://localhost:8420> work on the PC? If not, SkyDeck is not running.
2. Is the phone on the same Wi-Fi, with mobile data and VPN off?
3. Is the address right? A VPN on the PC can make SkyDeck pick the wrong one. Turn it off, or find the address
   with `ipconfig` and pass it with `--lan-ip`.
4. Is the firewall open? Follow [the firewall step](SETUP.md#6-allow-skydeck-through-windows-firewall) and check
   that Windows treats the network as private.
5. Did you once click **Cancel** in the firewall prompt? Windows then created blocking rules, which override
   allowing ones. In **Windows Defender Firewall > Advanced settings > Inbound Rules**, delete the blocking
   rules for Python and SkyDeck.
6. Does the router separate devices? Look for "client isolation" or "AP isolation" and turn it off. Guest,
   hotel, campus and office networks often do this and you cannot change it. In that case use a mobile
   hotspot from the PC or phone.

## "SkyDeck only accepts local connections"

You opened SkyDeck through a domain name or from outside the local network. Use the address SkyDeck prints. To watch
from away, follow [the Tailscale step](SETUP.md#10-watch-from-anywhere-optional).

## I cannot watch from away

1. Is the PC on, awake, and SkyDeck running? The app shows its stored copy otherwise.
2. Is Tailscale connected on both devices, with the same account?
3. Does **Settings**, **Away from home** on the PC say "Ready"?
4. Did you scan the code at home after you turned it on, and is SkyDeck still running since then?
5. Did you add the [firewall rule](SETUP.md#10-watch-from-anywhere-optional)?

## It asks for a code, or my phone was disconnected

SkyDeck connects one device at a time, until it closes. Click **Connect phone** on the PC and scan the code. If a code is refused, it was used
before; the page on the PC always shows the current one, the black window only the first.

## The Android app does not find my PC

Scan the code instead of typing it; it holds the address too. If a browser on the phone cannot open the page either, start with
[My phone cannot open the page](#my-phone-cannot-open-the-page).

## It worked before, but now my phone cannot connect

The PC's address changes when it switches between Wi-Fi, cable and USB tethering. Scan the QR code under **Connect phone** on
the PC again. A firewall rule for one kind of network, Public or Private, does not cover the other; `--check` shows
which applies.

## The co-pilot does not speak

- The button at the top must say **Voice on**. If it says **Tap for voice**, tap it.
- Turn up the media volume and switch off silent mode. Use **Settings > Test voice**.
- Check that the alert is switched on in Settings.
- V1 and rotate need your speeds, and top of descent needs a destination.
- A phone stops speaking when its screen locks.

## The co-pilot does not hear or understand me

- "No microphone found": connect one and choose it as the default input in Windows Settings, System, Sound.
- It listens but never reacts: in Windows Settings, Privacy and security, Microphone, turn on access for desktop apps. Check the input
  level in the sound settings as well.
- "Windows has no speech recognition": in Windows Settings, Time and language, Speech, add English (United States).
- It misunderstands you: use a headset, say the phrases from the [list](USER_GUIDE.md#talk-to-the-co-pilot), pause briefly before and after, and try
  the other accent in Settings.
- It reacts by itself: turn on "Only react after co-pilot" in Settings, or use a headset instead of loudspeakers.

## The map stays dark

Map images come from the internet. The aircraft, trail and destination still work without it.

## SimBrief import does not work

- **SimBrief does not know the user**: use the username or the numeric pilot ID from the SimBrief account settings, not
  your e-mail address or display name.
- **The wrong flight appears**: SimBrief only gives out your latest plan. Generate the flight again.
- **Nothing loads by itself**: this happens only while parked, for plans less than a day old, and not for a plan you
  removed or already flew. Tap **Import latest plan** to load it anyway.
- **Takeoff speeds are missing**: turn on runway analysis in SimBrief before generating the flight.

## I cannot set a PIN

SkyDeck accepts a new PIN only from the PC it runs on, at `http://localhost:8420`. The address with numbers does not
work for this, not even on the PC.

## I forgot the PIN

Set a new one on the PC. The old one is not needed. After too many wrong PINs, this also ends the wait.

## A control does nothing

Read the message at the top of the Controls page. "Did not confirm" usually means that the add-on ignores the standard
command. If the window shows "MSFS does not know the event", the aircraft profile has a wrong event name.

## The wrong checklist appears

Choose another one under **Checklist for this aircraft**; SkyDeck remembers it. If your own file does not appear,
the Checklist page shows what is wrong with it. Also check that its name ends in `.json` and not in `.json.txt`.

## An item is ticked although it is not done

Some add-ons report a wrong state to SkyDeck. Copy the checklist file and remove `auto` from the item, as described in
[the configuration guide](CONFIGURATION.md#checklists).

## The weather is missing

Many small airports publish no METAR or TAF. If all airports fail, check the PC's internet connection: the PC fetches
the weather, not the phone.

## It stays on "Waiting for MSFS…"

- Check that MSFS runs on the same PC and has reached the main menu.
- Run SkyDeck and MSFS as the same user, both as administrator or neither.
- Restart MSFS. SimConnect sometimes stops accepting connections after a crash.

## Windows or the antivirus program blocks SkyDeck.exe

- **"Windows protected your PC":** the file has no paid signature, so Windows does not know its publisher. If you got it from someone you
  trust, click **More info > Run anyway**.
- **The antivirus program removes it:** single-file Python programs are sometimes reported by mistake. Run SkyDeck with `start.bat`
  instead, or [build the .exe yourself](DEVELOPMENT.md#build-the-exe).
- **"SimConnect library" fails in the check:** the file may be damaged. Get it again.

## "No module named SimConnect"

Install again inside the virtual environment: `.\.venv\Scripts\python -m pip install -e .` or delete the `.venv`
folder and run `start.bat`.

## "Port 8420 is in use"

SkyDeck is probably already running in another window. Otherwise choose another port, for example
`--port 8421`, and change the firewall rule to match.

## Some values show a dash

MSFS did not provide them. The log names every variable it rejected.

## Autopilot, flaps or parking brake are wrong

The aircraft probably uses private variables. See [aircraft support](USER_GUIDE.md#aircraft-support) and
[aircraft profiles](CONFIGURATION.md#aircraft-profiles).

## Altitude differs from the cockpit

SkyDeck shows true altitude. The cockpit altimeter depends on its pressure setting and, at high altitude, on
standard pressure.

## Units are wrong

Choose them under **Settings > Units**. They apply to all devices. Altitudes stay in feet and speeds in knots.

## The HTTPS page shows a warning or does not open

- **"Your connection is not private":** the certificate is not trusted on this device yet. On an iPhone, the switch under
  **General > About > Certificate Trust Settings** is easy to miss. Firefox on Android does not accept own certificates by default.
- **It worked before:** the PC may have a new address. Restart SkyDeck and use the address in the black window. If you renamed the
  PC, install the certificate again.
- **It does not load at all:** the firewall must allow port 8443 too, see [step 6](SETUP.md#6-allow-skydeck-through-windows-firewall).
  To check, run `.\start.bat --https --check`.
- **The PIN is asked for again:** the HTTP and HTTPS pages are unlocked separately.

## High CPU use

SkyDeck should use only a few percent of one CPU core. Close dashboards you do not need and make sure only one
SkyDeck is running. If it stays high, start with `--log-level debug` and look for repeated errors.
