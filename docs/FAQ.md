# FAQ

**Do I have to install anything on my phone?**
No. It needs only a browser.

**Do I need Python on the PC?**
Not with `SkyDeck.exe`. Only `start.bat` needs it.

**Does the .exe have its own logbook?**
No. It uses the same data as `start.bat`, so you can switch at any time. Do not run both at once.

**Does it lower my frame rate?**
It should not be noticeable. In mock mode, with three devices connected, SkyDeck used 1 to 3% of one CPU
core. SkyDeck also runs at a lower priority, so MSFS always comes first. The effect inside MSFS has not been measured
yet.

**Can others see my flight over the internet?**
No. SkyDeck rejects addresses outside your local network. Do not forward its port on your router. Anyone on the
same Wi-Fi can open the dashboard.

**Can others on my Wi-Fi control my simulator?**
Not without your PIN, and until you set one, nobody can. On a Wi-Fi you share with strangers, do not set a PIN, or
enter it only on the [HTTPS page](SETUP.md#8-install-it-as-an-app). Over plain HTTP, someone who records the traffic can read it.

**Does it work without internet?**
Yes, except for map images, weather and SimBrief import. See
[which services SkyDeck contacts](CONFIGURATION.md#internet-services).

**Does SkyDeck send my flights to my virtual airline?**
No. It records the airline and flight number and prepares a report that you can paste. Use your airline's own software
if it requires one.

**Can the voice come from my PC instead of my phone?**
Yes. Turn voice on in the browser on the PC and leave the page open behind MSFS.

**Does it work with other games?**
No. It reads data that only Microsoft Flight Simulator provides.

**Does it work with MSFS 2024?**
It has not been tested.

**Does it work on Xbox?**
No. SimConnect exists only on PC.

**Can I run SkyDeck on a different PC than MSFS?**
No. SkyDeck uses a local connection. Run it on the gaming PC and open the page elsewhere.

**Why does the screen of my phone lock?**
Browsers let a page keep the screen on only over HTTPS. [Set it up once](SETUP.md#8-install-it-as-an-app) or choose a longer
screen timeout.

**Is it safe to install the certificate?**
It is made on your PC and limited to private addresses and the name of your PC, so it cannot be used to imitate a website. Its key never leaves the PC.
