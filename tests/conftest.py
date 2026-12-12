"""Shared test setup: point VA at a throwaway data dir before anything imports
the database engine, so tests never touch a real install."""
import os
import tempfile

_data = tempfile.mkdtemp(prefix="va-test-")
os.environ.setdefault("VA_DATA_DIR", _data)
os.environ.setdefault("SUBCACHE", os.path.join(_data, "subcache"))

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _no_landmines(monkeypatch):
    """Landmines are persisted per player kind; start every test with none."""
    from va import landmines
    monkeypatch.setattr(landmines, "_cur", {})
