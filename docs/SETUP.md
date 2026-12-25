# Setup

This guide assumes no Python experience. It takes about 10 minutes.

**With `SkyDeck.exe`** from the [latest release](https://github.com/Picchiiii/skydeck/releases/latest), skip steps 1 and 2. Put the file in any folder and double-click it. It needs neither Python nor internet
to start. Wherever this guide says `start.bat`, use `SkyDeck.exe`, with the same options. Both share one logbook and
the same settings.

## 1. Install Python

1. Download Python 3.11 or newer from [python.org](https://www.python.org/downloads/windows/).
2. Run the installer and tick **Add python.exe to PATH** on the first screen.
3. Click **Install Now**.
4. Open PowerShell from the Start menu and run `python --version`. It should print 3.11 or higher.

## 2. Start SkyDeck

Open the folder that contains `README.md` and double-click `start.bat`. The first start installs what SkyDeck
needs into this folder, which takes a few minutes and needs internet. Later starts take seconds.

If Windows shows "Windows protected your PC", click **More info > Run anyway**. Windows shows this for files
from the internet that have no publisher.

Your browser then opens <http://localhost:8420>. Keep the black window open while you fly. Press Ctrl+C in it, or
close it, to stop SkyDeck.

## 3. Check your PC

In File Explorer, click the address bar of the folder, type `powershell` and press Enter. Then run:

```powershell
.\start.bat --check
```

Every line should say OK. Lines marked `!!` explain what to do.

## 4. Try it without MSFS

```powershell
.\start.bat --mock
```

A simulated flight from Zurich to Geneva starts. To see a landing within three minutes, use
`.\start.bat --mock --mock-start approach`.

## 5. Use it with MSFS

Double-click `start.bat` before or after starting MSFS. The page shows "Waiting for MSFS…" until the simulator
runs. Nothing needs to be installed in MSFS.

## 6. Allow SkyDeck through Windows Firewall

Windows may ask about network access when SkyDeck first starts. Tick **Private networks** only, then click
**Allow access**.

If it did not ask, or your phone cannot connect, open PowerShell **as administrator** and run:

```powershell
New-NetFirewallRule -DisplayName "SkyDeck" -Direction Inbound -Protocol TCP -LocalPort 8420,8443 -Profile Private -RemoteAddress LocalSubnet -Action Allow
```

Port 8443 is needed only for [HTTPS](#8-install-it-as-an-app).

The rule applies only while Windows treats your network as private. For your home Wi-Fi, check this under
**Settings > Network & internet > Wi-Fi > (your network) > Private network**. Leave public networks, such as
those in hotels, set to Public.

To remove the rule: `Remove-NetFirewallRule -DisplayName "SkyDeck"`.

## 7. Connect your phone, tablet or laptop

1. Connect the device to the same network as the PC.
2. Scan the QR code with the camera of the phone. The page on the PC shows it at each start; later, **Connect phone** shows a new one.
   Without a camera, open the address shown there and type the code.

Each code works once and connects **one device**. Connecting another one cuts off the first. When you close SkyDeck, the connection ends, so
scan again after the next start. Browsers on the PC itself need no code.

To find the PC's address yourself, run `ipconfig` and look for **IPv4 Address** under your Wi-Fi or Ethernet
adapter. The page is at `http://<that address>:8420`.

If SkyDeck picks the wrong address, for example because of a VPN, pass the right one:
`.\start.bat --lan-ip 192.168.1.20`

The address changes when the PC switches networks, for example from Wi-Fi to USB tethering. Scan the new code
under **Connect phone** after switching.

## 8. Install it as an app

Without any setup you can put a shortcut on the home screen:

- **iPhone and iPad (Safari):** Share > **Add to Home Screen**. SkyDeck then opens without browser bars.
- **Android (Chrome):** menu > **Add to Home screen**. Over plain HTTP this creates a shortcut, not a full app.

### Android app

The SkyDeck app needs no certificate, keeps the screen on, and stores the logbook and replays on the phone, so they open while the PC is off.
It needs Android 10 or newer. Get it from the [website](https://skydeck-copilot.vercel.app/#app) or [build it](DEVELOPMENT.md#build-the-android-app), and open the `.apk` on the phone. Android asks
whether to allow apps from this source. Then start SkyDeck on the PC, connect the phone to the
same Wi-Fi and tap **Scan the code**.

Replays are copied on Wi-Fi only, unless you open one.

### With HTTPS, in the browser

With HTTPS, SkyDeck becomes a real app. It opens at once, even while the PC is off, keeps the screen on during a flight, and
nobody on the Wi-Fi can read along. Each device needs this setup once:

1. On the PC, start SkyDeck with `start-https.bat` instead of `start.bat`. For the .exe, create a shortcut to it, open the
   shortcut's **Properties** and add ` --https` at the end of **Target**.
2. On the phone, open the usual address from step 7, then **Settings**. Look for **This device**.
3. Tap **Download the certificate** and trust it as described there:
   - **iPhone and iPad:** use Safari. Install the profile in the Settings app, then turn on SkyDeck under **General > About >
     Certificate Trust Settings**. Without the second part it does not work.
   - **Android:** search the Settings app for "CA certificate", choose **Install anyway** and pick `skydeck.crt`. Android then warns
     that your network could be monitored; it does so for every certificate you add yourself. Use Chrome, because Firefox does not
     accept such certificates by default.
4. Open the `https://` address shown in step 3 of that page and install SkyDeck: **Install SkyDeck** in its Settings on Android,
   Share > **Add to Home Screen** on iPhone and iPad.

The certificate works only for private addresses and the name of your PC, never for websites. To be sure that you received the
right one, compare its SHA-256 fingerprint with the one in the black window.

If the address of the PC changes, restart SkyDeck. The certificate on the phone stays valid, but the installed app still opens
the old address. Give the PC a fixed address in your router to avoid that.

To undo it, delete the certificate on the phone and the folder `%LOCALAPPDATA%\SkyDeck\https` on the PC.

## 9. Start it with Windows (optional)

1. Press Win+R, type `shell:startup` and press Enter.
2. Right-click in the folder and choose **New > Shortcut**.
3. Choose `SkyDeck.exe`, `start.bat` or `start-https.bat` and name the shortcut SkyDeck.

To keep the browser closed at start, add ` --no-open` at the end of the shortcut's **Target**.

While MSFS is closed, SkyDeck only checks for it every 5 seconds.

## 10. Watch from anywhere (optional)

[Tailscale](https://tailscale.com/download) connects your own devices privately, wherever they are. Nothing is opened to the internet.
From away you can see the flight, map, alerts, logbook and replays. Controls, checklist ticks, settings and all other changes work only at home.

1. Install Tailscale on the PC and on the phone, and sign in to both with the same account.
2. On the PC, open **Settings** in SkyDeck and turn on **Let my own devices watch from anywhere**. It should say "Ready".
3. Before you leave, scan the code with the SkyDeck app at home and leave SkyDeck running on the PC. The app then switches by itself.
   Without the app, open the address shown in the settings in the browser of your phone and type the code.

After a restart of SkyDeck you need to scan again, so you cannot connect from away then. The app still shows its stored copy.

If it works at home but not from away, let Tailscale devices through the firewall. Open **PowerShell as administrator** and run:

```powershell
New-NetFirewallRule -DisplayName "SkyDeck away" -Direction Inbound -Protocol TCP -LocalPort 8420 -RemoteAddress 100.64.0.0/10 -Action Allow
```

Other people in your Tailscale network cannot watch without the code.
