# 0006: HTTP by default, HTTPS optional

Status: accepted, HTTPS planned for 0.7.0, 2026-12-25

## Context

Browsers offer full app installation, offline pages and the screen wake lock only over HTTPS. On a local network that needs a certificate the user must install on every device.

## Decision

Serve HTTP by default, so that scanning the QR code is enough. Add an optional HTTPS mode later.

## Consequences

Setup stays simple. Without HTTPS, Android gets a shortcut instead of an installed app, and the screen can lock.
