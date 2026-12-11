import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

from taskflow import create_app  # noqa: E402
from taskflow.config import Config  # noqa: E402


@pytest.fixture()
def client(tmp_path):
    """A fresh app with its own throwaway SQLite database for every test."""
    config = Config(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        environment="test",
        log_level="WARNING",
    )
    app = create_app(config)
    app.testing = True
    with app.test_client() as c:
        yield c
    app.extensions["db_engine"].dispose()
