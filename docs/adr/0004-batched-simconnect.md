# 0004: One batched SimConnect request

Status: accepted, 2026-12-25

## Context

The SimConnect package's high-level API requests variables one at a time and sleeps at least 10 ms for each. About 45 variables would take around half a second, but SkyDeck needs up to 30 samples per second. Values would also come from different moments.

## Decision

Use the package's DLL and function bindings, but register all variables in one data definition and request them together.

## Consequences

All values come from the same frame, at any rate SkyDeck needs. In return, SkyDeck decodes messages itself and handles rejected variables. The package version is pinned because its bindings are not a stable interface.
