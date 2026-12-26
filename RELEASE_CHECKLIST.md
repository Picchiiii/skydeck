# Release checklist

- [ ] `ruff format --check .`, `ruff check .` and `pytest` pass
- [ ] A full mock flight runs without errors in the log: `python -m skydeck --mock --mock-speed 10`
- [ ] The [checks in the simulator](docs/DEVELOPMENT.md#checks-in-the-simulator) pass, or the release notes say they were not done
- [ ] Documentation matches the code. Tests cover endpoints, options, settings, SimVars and button names, not the explanations
- [ ] [Screenshots](docs/DEVELOPMENT.md#screenshots) are retaken if the page looks different
- [ ] `__version__` in `skydeck/__init__.py` and the badge in `README.md` are updated
- [ ] `CHANGELOG.md`: `[Unreleased]` moved under the new version and date
- [ ] `ROADMAP.md` updated
- [ ] [.exe built](docs/DEVELOPMENT.md#build-the-exe) after the version change, signed if a certificate is set up, and `packaging/smoke_test.py` passes
- [ ] The .exe starts on a PC where Python was never installed
- [ ] Published together with the source code, as the AGPL license of the SimConnect package demands
- [ ] Release commit made and tagged: `git tag -a vX.Y.Z -m "vX.Y.Z"`
