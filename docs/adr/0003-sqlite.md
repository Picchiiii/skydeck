# 0003: SQLite for storage

Status: accepted, implementation planned for 0.3.0, 2026-12-25

## Context

The logbook, landings and settings must survive restarts. There is one user and one writing process.

## Decision

Use SQLite through Python's standard library.

## Consequences

There is nothing to install, and a backup is a copy of one file. Writes must stay off the event loop.
