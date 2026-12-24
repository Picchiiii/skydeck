# Release checklist

- [ ] `ruff format --check .`, `ruff check .` and `pytest` pass
- [ ] A full mock flight runs without errors in the log: `python -m skydeck --mock --mock-speed 10`
- [ ] The [checks in the simulator](docs/DEVELOPMENT.md#checks-in-the-simulator) pass, or the release notes say they were not done
- [ ] Documentation matches the code
- [ ] `__version__` in `skydeck/__init__.py` and the badge in `README.md` are updated
- [ ] `CHANGELOG.md`: `[Unreleased]` moved under the new version and date
- [ ] `ROADMAP.md` updated
- [ ] From 0.8.0: .exe built and smoke-tested on a PC without Python
- [ ] Release commit made and tagged: `git tag -a vX.Y.Z -m "vX.Y.Z"`
