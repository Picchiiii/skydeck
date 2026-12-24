# 0002: WebSocket for live data

Status: accepted, 2026-12-25

## Context

Browsers need up to 30 updates per second. Repeated HTTP requests at that rate waste CPU, and server-sent events go only one way, while remote controls (0.5.0) will need both directions.

## Decision

Use one WebSocket per browser with JSON messages of the form `{type, data}`.

## Consequences

Delay is low and new message types are easy to add. The client must handle reconnecting and dead connections itself.
