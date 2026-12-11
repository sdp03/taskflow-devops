def test_liveness(client):
    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.get_json() == {"status": "ok"}


def test_readiness_checks_database(client):
    res = client.get("/readyz")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ready"


def test_readiness_fails_without_database(client, monkeypatch):
    monkeypatch.setattr("taskflow.routes.db_is_healthy", lambda app: False)
    res = client.get("/readyz")
    assert res.status_code == 503


def test_version_endpoint(client):
    body = client.get("/version").get_json()
    assert body["version"] == "1.0.0"
    assert body["environment"] == "test"


def test_metrics_are_exposed(client):
    client.get("/healthz")
    res = client.get("/metrics")
    assert res.status_code == 200
    text = res.get_data(as_text=True)
    assert "taskflow_http_requests_total" in text
    assert "taskflow_http_request_duration_seconds" in text


def test_ui_renders(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"TaskFlow" in res.data


def test_init_db_retries_then_gives_up(monkeypatch):
    import pytest
    from flask import Flask
    from sqlalchemy.exc import OperationalError

    from taskflow import db

    calls = {"n": 0}

    def boom(engine):
        calls["n"] += 1
        raise OperationalError("SELECT 1", {}, Exception("db down"))

    monkeypatch.setattr(db.Base.metadata, "create_all", boom)
    with pytest.raises(OperationalError):
        db.init_db(Flask("t"), "sqlite://", attempts=3, delay=0)
    assert calls["n"] == 3
