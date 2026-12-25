# 0013: Offline voice commands with the speech engine of Windows

Status: accepted, 2026-12-25

## Context

The pilot wants to say "gear up" or "landing checklist, please" and get a spoken answer. Browsers have speech recognition, but
Chrome and Edge send the sound to a server, it needs HTTPS on phones, and each browser behaves differently. That breaks the
rule that SkyDeck stays in the local network.

## Decision

Use the speech engine that Windows brings along, with the microphone of the PC. `listener.ps1` runs it in Windows PowerShell and
exchanges JSON lines with SkyDeck. It is a separate process, so a crash of the engine does not stop SkyDeck.

- A fixed grammar holds everything that can be said. Every phrase is written once in `skydeck/voice/phrases.py`.
- Other speech goes to a dictation grammar and is ignored, so that chatter is not forced into the nearest command.
- Commands for the simulator go through `Controls.run` with all its rules. Turning the microphone on needs the PIN.
- Below a confidence of 0.7, the co-pilot asks before it acts. Numbers are always read back.
- The phrases differ from those of air traffic control, which may come out of the loudspeakers: "set altitude", not "climb to".
- The microphone is off after every start. It pauses while the co-pilot speaks, or it would hear itself.

## Consequences

It works offline, costs nothing and needs no package, but only with the phrases it knows. Windows has recognisers for American and
British English; other accents can be recognised less well.

With a synthetic American voice, 27 of 28 phrases were recognised, and none of 10 other sentences became a command. The British
recogniser was less certain, so American English is the default. No measurements with real voices exist yet.

Vosk would allow other accents, but needs a model of about 40 MB. It stays an option if the engine of Windows is not good enough.
