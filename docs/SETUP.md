# Setup

This guide assumes no Python experience. It takes about 10 minutes.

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
New-NetFirewallRule -DisplayName "SkyDeck" -Direction Inbound -Protocol TCP -LocalPort 8420 -Profile Private -RemoteAddress LocalSubnet -Action Allow
```

The rule applies only while Windows treats your network as private. For your home Wi-Fi, check this under
**Settings > Network & internet > Wi-Fi > (your network) > Private network**. Leave public networks, such as
those in hotels, set to Public.

To remove the rule: `Remove-NetFirewallRule -DisplayName "SkyDeck"`.

## 7. Connect your phone, tablet or laptop

1. Connect the device to the same network as the PC.
2. Scan the QR code in the black window or under **Settings** on the PC, or type the address shown next to "On other devices".

To find the PC's address yourself, run `ipconfig` and look for **IPv4 Address** under your Wi-Fi or Ethernet
adapter. The page is at `http://<that address>:8420`.

If SkyDeck picks the wrong address, for example because of a VPN, pass the right one:
`.\start.bat --lan-ip 192.168.1.20`

The address changes when the PC switches networks, for example from Wi-Fi to USB tethering. Scan the code
under **Settings** again after switching.

## 8. Add it to your home screen

- **iPhone and iPad (Safari):** Share > **Add to Home Screen**. SkyDeck then opens without browser bars.
- **Android (Chrome):** menu > **Add to Home screen**. Over plain HTTP this creates a shortcut, not a full app.

The full app install on Android needs HTTPS, planned for 0.8.0. Until then the screen may lock during a
flight; set a longer screen timeout on the device.

## 9. Start it with Windows (optional)

1. Press Win+R, type `shell:startup` and press Enter.
2. Right-click in the folder and choose **New > Shortcut**.
3. Choose the `start.bat` file and name the shortcut SkyDeck.

While MSFS is closed, SkyDeck only checks for it every 5 seconds.
