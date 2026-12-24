"""Settings for all tests."""

import pytest

from skydeck import online


@pytest.fixture(autouse=True)
def no_internet(monkeypatch):
    """Keep tests independent of outside services."""

    def refuse(url, service):
        raise online.OnlineError(f"Can't reach {service}. Check your internet connection.")

    monkeypatch.setattr(online, "_fetch", refuse)
