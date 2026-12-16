import pytest

from tracker import db, ui


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    """Tests never read the real settings, so they can never touch the real database."""
    values = {}
    monkeypatch.setattr(db, "setting", lambda name: values.get(name, ""))
    ui.from_database.clear()
    yield values
    ui.from_database.clear()
