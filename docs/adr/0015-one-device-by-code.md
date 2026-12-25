# 0015: One device, connected by a code from the screen

Status: accepted, 2026-12-25

## Context

Until now every device on the same Wi-Fi could open the dashboard, and only the controls needed a PIN. The user wants one phone, connected by a QR code that is new every time, and a connection that ends when SkyDeck closes.

## Decision

The PC shows a random code of 8 characters, as QR code and as text, only to browsers on the PC itself. A device exchanges it for a cookie. The code is replaced at once, and the device before is cut off, its live connection too. Codes and cookie live in memory only. `OneDeviceMiddleware` guards all of `/api` and the WebSocket except `/api/version` and `/api/pair`, so no endpoint can forget it. The QR code holds the code after `#`, which browsers do not send, so it never appears in a log.

The newest scan wins. The alternative, to refuse a second device, would lock the user out after losing a phone or clearing a browser. Whoever sees the screen of the PC may decide.

The PIN stays. The code says which device is connected, the PIN whether it may move the aircraft.

## Consequences

Every start needs a new scan, also before leaving home to watch from away. Two devices at once are not possible. Over plain HTTP, somebody who records the Wi-Fi traffic could copy the cookie until SkyDeck closes, as with the PIN session; HTTPS and Tailscale prevent that. Browsers on the PC itself never need a code.
