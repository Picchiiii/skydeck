# Development

## Set up

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -e .[dev]
```

The project structure is described in [CLAUDE.md](../CLAUDE.md#architecture).

## Test and lint

```powershell
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\ruff format .
.\.venv\Scripts\ruff check .
```

The bridge tests use a fake SimConnect DLL that speaks the real message format. They run on Windows only and
do not need MSFS.

## Mock mode

| Goal | Options after `--mock` |
| --- | --- |
| Watch a landing | `--mock-start approach` |
| See a whole flight in about 4 minutes | `--mock-speed 10` |
| Test reconnecting | `--mock-drop 20` |

The simulated flight has its destination set and uses its own logbook. It starts again one minute after it ends. At high speeds, short events such as the flare span only a
few samples.

## Checks in the simulator

Mock mode cannot prove that MSFS behaves as expected. With MSFS running, go through the
[guided test](USER_GUIDE.md#test-in-the-simulator) with each aircraft and keep its report. Then check that:

- [ ] SkyDeck connects when started before MSFS, and when started during a flight
- [ ] The log has no "MSFS rejected" lines
- [ ] Values match the cockpit, above all the signs of pitch and bank
- [ ] Every button on the Controls page moves the right control, and "did not confirm" appears only where the user guide says so
- [ ] Pausing, returning to the menu and closing MSFS show the right message
- [ ] Changing aircraft logs the right profile
- [ ] Height callouts match the aircraft's own, and 10 ft is called just before touchdown
- [ ] The landing rate is plausible for a default aircraft and for each add-on
- [ ] A replay matches the flight, and its approach check is plausible
- [ ] Parking, then loading another flight, gives two logbook entries

## Debugging

- `--log-level debug` shows SimConnect errors.
- <http://localhost:8420/api/telemetry> shows the current values.
- <http://localhost:8420/api/docs> lists the REST API. This page alone loads files from the internet.
- MSFS developer mode has a SimVar inspector for looking up variable names.

## Screenshots

```powershell
.\.venv\Scripts\python -m pip install -e .[dev,build]
.\.venv\Scripts\python tools\screenshots.py
```

This flies a simulated flight in a hidden browser and replaces every picture in `docs/images` in about a minute. Run it after a visible
change and look at the result. The logbook in the pictures is made up, and the address is an example.

## Runway data

`skydeck/data/runways.csv` is made from the public list of OurAirports. To update it, download
[runways.csv](https://davidmegginson.github.io/ourairports-data/runways.csv) and run:

```powershell
.\.venv\Scripts\python tools\runways.py runways.csv
```

## Website

`website/` holds the public page about SkyDeck. It is static, uses the design of the app and runs on Vercel, apart from the app itself.
The download is off until you turn it on:

```powershell
.\.venv\Scripts\python website\publish.py on    # publish with the download of dist\SkyDeck.exe
.\.venv\Scripts\python website\publish.py off   # publish without it
.\.venv\Scripts\python website\publish.py       # publish changes, download as before
```

`download-on.bat` and `download-off.bat` in the same folder do the first two with a double click. When the download is off, the file is not
on the server at all. With the download on, `publish.py` also writes `update.json` with the version, the notes of the changelog and the
SHA-256 of both files, which SkyDeck and the app read to offer the update. After a new version, build the .exe and the app first and then publish again. The name of the maker and the address are in `site.toml`.
Look at it at phone sizes from 320 px before publishing.

## Build the .exe

```powershell
.\.venv\Scripts\python -m pip install -e .[dev,build]
.\.venv\Scripts\python -m PyInstaller --noconfirm packaging\skydeck.spec
.\.venv\Scripts\python packaging\sign.py         # skipped without a certificate
.\.venv\Scripts\python packaging\smoke_test.py
```

`sign.py` signs the .exe with `signtool` and checks the signature with `signtool verify /pa`, if `SKYDECK_SIGN_THUMBPRINT` names a
code-signing certificate in your certificate store, or `SKYDECK_SIGN_ARGS` holds the `signtool sign` options of a signing service such as
Azure Trusted Signing. Without either it does nothing. Sign before publishing, because `update.json` holds the checksum of the signed file.
A self-signed certificate does not help: Windows trusts it no more than an unsigned file.

This takes about two minutes and creates `dist\SkyDeck.exe`. The smoke test runs it without Python in the search path. Git does not
track the file. New files in `skydeck/data` and `skydeck/web` are included by themselves. A module that is only imported by name at run
time has to be added to `hiddenimports` in the recipe. See [the decision record](adr/0012-single-exe.md) for
the license conditions when you pass the .exe on.

## Build the Android app

You need JDK 17 or newer and the Android SDK, with `JAVA_HOME` and `ANDROID_HOME` set.

```powershell
cd android
.\gradlew.bat assembleDebug      # for tests; installs next to the real app
.\gradlew.bat assembleRelease    # app\build\outputs\apk\release
.\gradlew.bat testReleaseUnitTest  # tests of the update check, on the PC
```

The version comes from `skydeck/__init__.py`. The release is signed with the key in `%USERPROFILE%\.skydeck-signing`, described by
`signing.properties` there (`file`, `alias`, `password`). Without it the result is unsigned and phones refuse it. Never commit the key, and keep a backup: Android accepts
updates only with the same key. In the emulator, the PC has the address `10.0.2.2`. Debug builds look for updates at `http://10.0.2.2:8767/update.json`, so a test file on the PC can offer one; `--update-url` does the same for SkyDeck on the PC. The app contains [ZXing](https://github.com/zxing/zxing) (Apache License 2.0) to read QR codes.

## Release

Follow [RELEASE_CHECKLIST.md](../RELEASE_CHECKLIST.md). The version lives only in `skydeck/__init__.py`;
`pyproject.toml` reads it from there.
