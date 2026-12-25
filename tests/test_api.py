import logging
import json

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_serves_webpage() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Savanna" in response.text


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
