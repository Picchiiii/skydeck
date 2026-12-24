# 0010: A PIN set on the PC protects the controls

Status: accepted, 2026-12-25

## Context

From 0.5.0, SkyDeck can move the gear, flaps and other controls. Anyone on the same Wi-Fi can open the dashboard, so
access to it is not enough to allow control. Accounts and passwords would be too much for a flight with a phone in hand.

## Decision

Controls stay off until a PIN is set, and only a browser on the PC itself can set it. Each device enters the PIN once
and gets a session of 12 hours. Wrong PINs lead to a growing wait for all devices. The server, not the page, checks
every command.

## Consequences

Nobody on the network can choose the first PIN or guess one in reasonable time. Someone who keeps entering wrong PINs
can delay a new device, but not one that is already unlocked. Without HTTPS, which is
[optional and planned](0006-http-by-default.md), the PIN crosses the Wi-Fi unencrypted. The Wi-Fi's own encryption
protects it at home; on shared networks, leave the PIN unset. Users should not reuse a PIN that protects something
important.
