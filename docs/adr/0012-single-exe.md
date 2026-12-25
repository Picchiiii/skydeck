# 0012: A single .exe built with PyInstaller

Status: accepted, 2026-12-25

## Context

Installing Python is the hardest step for people who only want to fly. SkyDeck needs a DLL, data files and packages with
compiled parts, so copying the source is not enough.

## Decision

Build `SkyDeck.exe` with PyInstaller as one file. The recipe is `packaging/skydeck.spec`. `start.bat` stays for running from source.

- The .exe keeps its console window. It shows the addresses, the QR code and problems, and closing it stops SkyDeck.
- `SimConnect.dll` counts as a binary, so that PyInstaller adds the Visual C++ runtime it needs.
- UPX compression is off, because antivirus software often distrusts compressed programs.
- `packaging/smoke_test.py` checks the result without Python in the search path and in a folder with spaces and accents.

## Consequences

The file is about 21 MB and unpacks itself to the temporary folder at each start, which takes a few seconds. It is not signed, so
Windows warns about it after a download. A signature needs a paid certificate.

The .exe contains the `SimConnect` Python package, which has the AGPL-3.0 license. Using the .exe privately has no conditions. Whoever
passes it on has to follow that license, which includes offering the complete source code. SkyDeck's own source stays under
the MIT license. `SkyDeck.exe --licenses` prints the licenses of everything inside.
