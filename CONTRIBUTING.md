# Contributing

Set up your environment with [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Branches

Branch from `main` and name the branch after the kind of change: `feat/live-map`, `fix/reconnect-loop`,
`docs/setup-guide`.

## Commits

Use [Conventional Commits](https://www.conventionalcommits.org/): `feat:`, `fix:`, `docs:`, `refactor:`,
`test:` or `chore:`, then a short description in the imperative. Example: `fix: keep polling while paused`.

## Before you commit

```powershell
.\.venv\Scripts\ruff format .
.\.venv\Scripts\ruff check .
.\.venv\Scripts\python -m pytest
```

All three must pass. A change is complete only when its tests and documentation are updated and it has an
entry under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md).
