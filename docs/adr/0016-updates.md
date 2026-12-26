# 0016: Updates from the website, checked by their SHA-256

Status: accepted, 2026-12-26

## Context

Users downloaded every new `SkyDeck.exe` and app by hand. The user wants the app to say when a new version is out and to install it on request,
like their other app PocketFix, with a switch to turn this off.

## Decision

`website/publish.py` writes `update.json` next to the downloads: version, notes from the changelog, and for each download its address, size and
SHA-256. Vercel serves it with `no-cache`. SkyDeck on the PC and the Android app each read it when they start, if automatic updates are on. SkyDeck on the PC reads it once a day
while it stays open, and keeps an offer back until the flight is over.

A file is accepted only from the same site as `update.json`, and kept only if size and SHA-256 match. On the PC, the download goes next to the
running `SkyDeck.exe`. Windows does not let a running program be replaced, so "Restart into it" writes a small batch file that waits until SkyDeck
has closed, moves the new file into place and starts it with the same options; if the move never works, it starts the old one again. The Android
app hands the file to the system installer, which asks the user and accepts it only with the same signing key. Silent installs are not possible
for apps outside a store.

Only a browser on the PC sees the offer, downloads and restarts, as with restoring a backup. Every failure is quiet and leaves no file behind.

## Consequences

The website is now contacted at each start, listed in [the configuration](../CONFIGURATION.md#internet-services); nothing but the request is
sent. `SkyDeck.exe` is not signed, so the checksum is as trustworthy as HTTPS to the website. Code signing would add a second check. Turning off
the download on the website also removes `update.json`, so nobody is offered a version that is not there.
