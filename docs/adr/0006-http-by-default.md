# 0006: HTTP by default, HTTPS optional

Status: accepted, 2026-12-25

## Context

Browsers offer full app installation, offline pages and the screen wake lock only over HTTPS. On a local network that needs a certificate the user must install on every device.

## Decision

Serve HTTP by default, so that scanning the QR code is enough. `--https` adds HTTPS on a second port, with [an own certificate authority](0011-own-certificate-authority.md).

## Consequences

Setup stays simple. Without HTTPS, Android gets a shortcut instead of an installed app, and the screen can lock.
