# 0014: Watch from away through Tailscale, and an Android app around the pages

Status: accepted, 2026-12-25. Changes [0005](0005-lan-only.md) for one address range.

## Context

The user wants to see a flight and the logbook from anywhere, on an Android phone, also while the PC is off. Until now SkyDeck answered only the local network.

## Decision

SkyDeck accepts devices of the user's own Tailscale network once this is turned on, which works only on the PC itself. The setting is off by default. `LanOnlyMiddleware` lets them in only if the connection arrived at the Tailscale address of the PC, because some internet providers use the same range for their customers. It answers only GET, HEAD and the WebSocket, which ignores what clients send. Backups stay at home. The Host and Origin checks apply as before.

The Android app is a web view that opens the pages of the PC itself. It keeps a copy of the pages, the logbook and the replays, and shows it while the PC does not answer. It recognises the PC by a random id.

## Alternatives

- Port forwarding opens the PC to the whole internet.
- A server in between costs money and holds private data.
- Changes from away, behind the PIN, were left out on request of the user: nobody should move the gear of an aircraft that they cannot see.
- A separate native interface would double every page.

## Consequences

The user needs a Tailscale account and its app on both devices. Tailscale encrypts the connection, so plain HTTP is enough. New endpoints that change something are refused from away without extra work, but a GET endpoint must never change anything.
