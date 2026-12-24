# Setup

This guide assumes no Python experience. It takes about 15 minutes.

## 1. Install Python

1. Download Python 3.11 or newer from [python.org](https://www.python.org/downloads/windows/).
2. Run the installer and tick **Add python.exe to PATH** on the first screen.
3. Click **Install Now**.
4. Open PowerShell from the Start menu and run `python --version`. It should print 3.11 or higher.

## 2. Open the SkyDeck folder

In File Explorer, open the folder that contains `README.md`. Click the address bar, type `powershell` and
press Enter. Run all commands below in that window.

## 3. Install SkyDeck

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e .
```

The first command creates a private Python environment inside this folder. The second one installs SkyDeck
into it. Neither affects other programs.

## 4. Try it without MSFS

```powershell
.\.venv\Scripts\python -m skydeck --mock
```

Open <http://localhost:8420> on the PC. A simulated flight from Zurich to Geneva starts. To begin in the air,
add `--mock-start cruise`. Press Ctrl+C in PowerShell to stop.

## 5. Use it with MSFS

```powershell
.\.venv\Scripts\python -m skydeck
```

You can start SkyDeck before or after MSFS. The page shows "Waiting for MSFS…" until the simulator runs.
Nothing needs to be installed in MSFS.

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
2. Scan the QR code in the PowerShell window, or type the address shown next to "On other devices".

To find the PC's address yourself, run `ipconfig` and look for **IPv4 Address** under your Wi-Fi or Ethernet
adapter. The page is at `http://<that address>:8420`.

If SkyDeck picks the wrong address, for example because of a VPN, pass the right one:
`.\.venv\Scripts\python -m skydeck --lan-ip 192.168.1.20`

## 8. Add it to your home screen

- **iPhone and iPad (Safari):** Share > **Add to Home Screen**. SkyDeck then opens without browser bars.
- **Android (Chrome):** menu > **Add to Home screen**. Over plain HTTP this creates a shortcut, not a full app.

The full app install on Android needs HTTPS, planned for 0.8.0. Until then the screen may lock during a
flight; set a longer screen timeout on the device.

## 9. Start it with Windows (optional)

1. Press Win+R, type `shell:startup` and press Enter.
2. Right-click in the folder and choose **New > Shortcut**.
3. As the location, enter this with your own path:
   `C:\path\to\skydeck\.venv\Scripts\python.exe -m skydeck`
4. Name it SkyDeck.

While MSFS is closed, SkyDeck only checks for it every 5 seconds.
