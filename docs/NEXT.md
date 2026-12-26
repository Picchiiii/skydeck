# Left to do

Work on 1.8.0 stopped here on 2026-12-26 to free the PC for other work. The code is on the branch `wip/1.8.0`. `main` and the
live site stay at 1.7.0, which works.

## Built on wip/1.8.0, not released

All four parts are written. Their own tests pass: `tests/test_update.py`, `tests/test_signing.py` and the Android unit tests
(`gradlew testReleaseUnitTest`, 6 of 6). The version is already 1.8.0, with a changelog entry and documentation.

- **Daily update check.** SkyDeck checks again every 24 hours while it stays open. During a flight the offer waits until you have
  parked. After **Later**, it is not offered again until the next start (`POST /api/update/later`).
- **Download progress in the Android app.** The dialog shows a bar and a percentage, and **Cancel** stops the download.
- **Clean-up of old downloads.** At each start, SkyDeck deletes files named `SkyDeck-<version>.exe` and `.exe.part` in its download
  folders. It never deletes the running file or any other name.
- **Optional code signing.** `packaging/sign.py` signs and verifies the .exe when `SKYDECK_SIGN_THUMBPRINT` or `SKYDECK_SIGN_ARGS`
  is set, and does nothing otherwise.

## Tests not run yet

- The full pytest suite on the branch. It was running when the work stopped. Run `ruff format --check .`, `ruff check .` and `pytest`.
- The .exe for 1.8.0 was not built, signed or smoke-tested. The 1.8.0 release APK was built with the usual key.
- End to end in mock mode with a local `update.json`:
  - the offer appears after parking and not during a flight;
  - **Later** holds until a restart;
  - an old `SkyDeck-<version>.exe` is deleted at the next start;
  - for a quicker test of the daily check, temporarily lower `CHECK_EVERY_S`.
- A real restart of the built 1.8.0 .exe, as was done for 1.7.0.

## Android device check

Not done for 1.7.0 or 1.8.0, because the emulators belonged to another session and the real phone was not to be used. Install the debug
app on an emulator. Then serve a test `update.json` and APK at `http://10.0.2.2:8767/`, with a higher `versionCode`. Check that the
dialog, the progress bar and Cancel work, and that the Android installer asks to Install. Then do it once on the real phone with the
release build.

## Releasing 1.8.0

Merge `wip/1.8.0` into `main`, then follow [the release checklist](../RELEASE_CHECKLIST.md):

1. Build the .exe, then run `packaging/sign.py` and `packaging/smoke_test.py`.
2. Build the APK with the same key.
3. Commit, tag `v1.8.0` and make the GitHub release.
4. Run `website/publish.py`, then check that `update.json` says 1.8.0 with matching checksums.

## Code-signing options

No code-signing certificate and no signtool are on this PC. A self-signed certificate does not help with Windows SmartScreen.
Prices are rough and from memory, so check them before buying.

- **Azure Trusted Signing (Artifact Signing):** about 10 US dollars a month, about 120 a year. It needs an Azure account and an
  identity check, which was limited to organizations and to individuals in some countries, so check whether it is open to you.
  Signing runs with signtool and a small client library: set `SKYDECK_SIGN_ARGS` to its `/dlib` and `/dmdf` options. Signatures
  build up SmartScreen reputation like an OV certificate.
- **OV code-signing certificate** (for example Certum, Sectigo or DigiCert resellers): about 70 to 400 US dollars a year. Since 2023
  the key must be on a hardware token or in a cloud HSM, which can cost extra. Certum's open-source certificate is the cheapest,
  about 30 to 60 euros a year plus a card reader. Set `SKYDECK_SIGN_THUMBPRINT`. SmartScreen warnings fade as downloads build
  reputation.
- **EV certificate:** about 250 to 600 US dollars a year, on a token, and usually for organizations only. Since 2024 it no longer
  removes SmartScreen warnings at once, so it is rarely worth the extra cost here.
- **Nothing:** the .exe stays unsigned. The SHA-256 in `update.json` and HTTPS still protect updates. Users keep clicking
  **More info > Run anyway**.
