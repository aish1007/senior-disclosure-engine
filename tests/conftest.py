import json
from datetime import date, datetime
from pathlib import Path

import pytest

from app import ACME_TIME, create_app

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 11)
APPLICANT = {"X-User-Id": "1"}


def load_template() -> dict:
    return json.loads((ROOT / "templates" / "disclosure.json").read_text())


@pytest.fixture(autouse=True)
def isolated_database(tmp_path, monkeypatch):
    """Every test gets its own database file; the repo's acme.db is never touched."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")


@pytest.fixture
def app():
    return create_app({"CLOCK": lambda: datetime(2026, 12, 11, 10, 0, tzinfo=ACME_TIME)})


@pytest.fixture
def client(app):
    return app.test_client()
