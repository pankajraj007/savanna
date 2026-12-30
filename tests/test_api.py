import json
import logging

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_serves_webpage() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "TalkToBroker" in response.text


def test_static_stylesheet_is_served() -> None:
    response = client.get("/static/styles.css")
    assert response.status_code == 200
    assert "text/css" in response.headers["content-type"]


def test_favicon_returns_no_content() -> None:
    response = client.get("/favicon.ico")
    assert response.status_code == 204


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_portfolio_endpoint_reads_saved_snapshot(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    saved = {"holdings": [], "summary": {}, "refreshed_at": "2026-12-29T00:00:00+00:00"}
    monkeypatch.setattr("app.main.get_latest_portfolio", lambda: saved)
    response = client.get("/api/portfolio")

    assert response.status_code == 200
    assert response.json() == saved


def test_portfolio_endpoint_prompts_when_no_snapshot_exists(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.portfolio_store import PortfolioSnapshotNotFoundError

    def no_snapshot():  # type: ignore[no-untyped-def]
        raise PortfolioSnapshotNotFoundError("Select Sync from Zerodha to load one.")

    monkeypatch.setattr("app.main.get_latest_portfolio", no_snapshot)
    response = client.get("/api/portfolio")

    assert response.status_code == 404
    assert "Sync from Zerodha" in response.json()["detail"]


def test_portfolio_endpoint_reports_missing_database_configuration(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.portfolio_store import PortfolioDatabaseNotConfiguredError

    def missing_credentials():  # type: ignore[no-untyped-def]
        raise PortfolioDatabaseNotConfiguredError("Set PostgreSQL credentials in .env.postgres.")

    monkeypatch.setattr("app.main.get_latest_portfolio", missing_credentials)
    response = client.get("/api/portfolio")

    assert response.status_code == 503
    assert "PostgreSQL credentials" in response.json()["detail"]


def test_portfolio_refresh_reports_missing_zerodha_credentials(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.portfolio import PortfolioNotConfiguredError

    def missing_credentials():  # type: ignore[no-untyped-def]
        raise PortfolioNotConfiguredError("Set the Zerodha credentials in .env.")

    monkeypatch.setattr("app.main.refresh_portfolio_from_zerodha", missing_credentials)
    response = client.post("/api/portfolio/refresh")

    assert response.status_code == 503
    assert "Zerodha credentials" in response.json()["detail"]


def test_portfolio_refresh_returns_new_snapshot(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    snapshot = {"holdings": [], "summary": {}, "refreshed_at": "2026-12-29T01:00:00+00:00"}
    monkeypatch.setattr("app.main.refresh_portfolio_from_zerodha", lambda: snapshot)
    response = client.post("/api/portfolio/refresh")

    assert response.status_code == 200
    assert response.json() == snapshot


def test_portfolio_refresh_returns_saved_snapshot_with_warning(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    snapshot = {
        "holdings": [{"symbol": "ACME"}],
        "summary": {"current_value": 600.0},
        "refreshed_at": "2026-12-28T10:00:00+00:00",
        "sync_warning": "Zerodha sync failed. Saved portfolio data last updated at 2026-12-28T10:00:00+00:00.",
    }
    monkeypatch.setattr("app.main.refresh_portfolio_from_zerodha", lambda: snapshot)
    response = client.post("/api/portfolio/refresh")

    assert response.status_code == 200
    assert response.json()["holdings"] == snapshot["holdings"]
    assert "last updated at" in response.json()["sync_warning"]


def test_portfolio_refresh_maps_expired_token_to_unauthorized(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.portfolio import PortfolioAuthenticationError

    def expired_token():  # type: ignore[no-untyped-def]
        raise PortfolioAuthenticationError("Generate a fresh Kite access token.")

    monkeypatch.setattr("app.main.refresh_portfolio_from_zerodha", expired_token)
    response = client.post("/api/portfolio/refresh")

    assert response.status_code == 401
    assert "fresh Kite access token" in response.json()["detail"]


def test_agent_request_requires_task() -> None:
    response = client.post("/agent/run", json={})
    assert response.status_code == 422


def test_agent_failure_is_logged_and_returns_502(monkeypatch, caplog) -> None:  # type: ignore[no-untyped-def]
    async def fail_agent(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise RuntimeError("LM Studio failed")

    monkeypatch.setattr("app.main.run_agent", fail_agent)
    with caplog.at_level(logging.ERROR, logger="app.main"):
        response = client.post("/agent/run", json={"task": "Hi"})

    assert response.status_code == 502
    assert "Agent request failed" in caplog.text
    assert "RuntimeError" in caplog.text


def test_agent_timeout_returns_504(monkeypatch, caplog) -> None:  # type: ignore[no-untyped-def]
    async def timeout_agent(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise TimeoutError("LM Studio response timed out")

    monkeypatch.setattr("app.main.run_agent", timeout_agent)
    with caplog.at_level(logging.WARNING, logger="app.main"):
        response = client.post("/agent/run", json={"task": "Write a detailed summary"})

    assert response.status_code == 504
    assert "increase LLM_REQUEST_TIMEOUT" in response.json()["detail"]
    assert "Agent request timed out" in caplog.text


def test_agent_stream_sends_tokens_and_completion(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    async def fake_stream(*args, **kwargs):  # type: ignore[no-untyped-def]
        yield "Hello"
        yield " world"

    monkeypatch.setattr("app.main.stream_agent_tokens", fake_stream)
    response = client.post("/agent/stream", json={"task": "Hi"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]
    assert events == [
        {"type": "token", "text": "Hello"},
        {"type": "token", "text": " world"},
        {"type": "done"},
    ]
