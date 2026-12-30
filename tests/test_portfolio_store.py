import pytest
from pydantic import SecretStr

from app import portfolio_store
from app.portfolio import PortfolioAuthenticationError, PortfolioUnavailableError


def _configured_settings():  # type: ignore[no-untyped-def]
    from app.config import Settings

    return Settings(postgres_password=SecretStr("test-database-password"))


@pytest.mark.parametrize(
    "sync_error",
    [
        PortfolioAuthenticationError("Kite session expired."),
        PortfolioUnavailableError("Kite is temporarily unavailable."),
    ],
)
def test_failed_zerodha_sync_returns_saved_snapshot_with_warning(
    monkeypatch: pytest.MonkeyPatch,
    sync_error: Exception,
) -> None:
    saved_snapshot = {
        "holdings": [{"symbol": "ACME", "current_price": 120.0}],
        "summary": {"current_value": 600.0},
        "refreshed_at": "2026-12-28T10:00:00+00:00",
    }

    def fail_sync():  # type: ignore[no-untyped-def]
        raise sync_error

    monkeypatch.setattr(portfolio_store, "get_settings", _configured_settings)
    monkeypatch.setattr(portfolio_store, "fetch_portfolio", fail_sync)
    monkeypatch.setattr(portfolio_store, "get_latest_portfolio", lambda: saved_snapshot.copy())

    result = portfolio_store.refresh_portfolio_from_zerodha()

    assert result["holdings"] == saved_snapshot["holdings"]
    assert result["summary"] == saved_snapshot["summary"]
    assert result["refreshed_at"] == saved_snapshot["refreshed_at"]
    assert "last updated at" in result["sync_warning"]
    assert result["refreshed_at"] in result["sync_warning"]


def test_failed_zerodha_sync_without_saved_snapshot_raises_original_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.portfolio_store import PortfolioSnapshotNotFoundError

    def fail_sync():  # type: ignore[no-untyped-def]
        raise PortfolioAuthenticationError("Kite session expired.")

    def no_saved_snapshot():  # type: ignore[no-untyped-def]
        raise PortfolioSnapshotNotFoundError("No saved snapshot.")

    monkeypatch.setattr(portfolio_store, "get_settings", _configured_settings)
    monkeypatch.setattr(portfolio_store, "fetch_portfolio", fail_sync)
    monkeypatch.setattr(portfolio_store, "get_latest_portfolio", no_saved_snapshot)

    with pytest.raises(PortfolioAuthenticationError, match="session expired"):
        portfolio_store.refresh_portfolio_from_zerodha()
