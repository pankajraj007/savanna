from datetime import UTC, datetime

import pytest
from pydantic import SecretStr

from app import portfolio
from app.portfolio import PortfolioAuthenticationError, fetch_portfolio


class FakeKite:
    def __init__(self, api_key: str) -> None:
        assert api_key == "test-api-key"
        self.access_token = ""

    def set_access_token(self, access_token: str) -> None:
        self.access_token = access_token

    def holdings(self) -> list[dict[str, object]]:
        assert self.access_token == "test-access-token"
        return [
            {
                "tradingsymbol": "ACME",
                "exchange": "NSE",
                "quantity": 4,
                "t1_quantity": 1,
                "average_price": 100,
                "last_price": 120,
            },
            {
                "tradingsymbol": "BETA",
                "exchange": "BSE",
                "quantity": 2,
                "average_price": 150,
                "last_price": 125,
            },
        ]


def _configured_settings():  # type: ignore[no-untyped-def]
    from app.config import Settings

    return Settings(
        zerodha_api_key=SecretStr("test-api-key"),
        zerodha_api_secret=SecretStr("test-api-secret"),
        zerodha_access_token=SecretStr("test-access-token"),
    )


def test_fetch_portfolio_calculates_live_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(portfolio, "get_settings", _configured_settings)
    monkeypatch.setattr(portfolio, "KiteConnect", FakeKite)

    result = fetch_portfolio()

    assert result["holdings"] == [
        {
            "name": "ACME",
            "symbol": "ACME",
            "exchange": "NSE",
            "isin": None,
            "quantity": 5.0,
            "settled_quantity": 4.0,
            "t1_quantity": 1.0,
            "average_price": 100.0,
            "current_price": 120.0,
            "investment": 500.0,
            "market_value": 600.0,
            "profit_loss": 100.0,
            "profit_loss_percent": 20.0,
        },
        {
            "name": "BETA",
            "symbol": "BETA",
            "exchange": "BSE",
            "isin": None,
            "quantity": 2.0,
            "settled_quantity": 2.0,
            "t1_quantity": 0.0,
            "average_price": 150.0,
            "current_price": 125.0,
            "investment": 300.0,
            "market_value": 250.0,
            "profit_loss": -50.0,
            "profit_loss_percent": -16.67,
        },
    ]
    assert result["summary"] == {
        "total_investment": 800.0,
        "current_value": 850.0,
        "profit_loss": 50.0,
        "return_percent": 6.25,
    }
    refreshed_at = datetime.fromisoformat(result["refreshed_at"])
    assert refreshed_at.utcoffset() == datetime.now(UTC).utcoffset()


def test_fetch_portfolio_requires_all_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import Settings
    from app.portfolio import PortfolioNotConfiguredError

    monkeypatch.setattr(
        portfolio,
        "get_settings",
        lambda: Settings(
            zerodha_api_key=None,
            zerodha_api_secret=None,
            zerodha_access_token=None,
        ),
    )
    with pytest.raises(PortfolioNotConfiguredError):
        fetch_portfolio()


def test_fetch_portfolio_does_not_require_api_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import Settings

    monkeypatch.setattr(
        portfolio,
        "get_settings",
        lambda: Settings(
            zerodha_api_key=SecretStr("test-api-key"),
            zerodha_api_secret=None,
            zerodha_access_token=SecretStr("test-access-token"),
        ),
    )
    monkeypatch.setattr(portfolio, "KiteConnect", FakeKite)

    result = fetch_portfolio()

    assert result["summary"]["current_value"] == 850.0


def test_fetch_portfolio_maps_expired_token_without_leaking_it(monkeypatch: pytest.MonkeyPatch) -> None:
    from kiteconnect.exceptions import TokenException

    class ExpiredKite(FakeKite):
        def holdings(self) -> list[dict[str, object]]:
            raise TokenException("test-access-token expired")

    monkeypatch.setattr(portfolio, "get_settings", _configured_settings)
    monkeypatch.setattr(portfolio, "KiteConnect", ExpiredKite)

    with pytest.raises(PortfolioAuthenticationError) as error:
        fetch_portfolio()
    assert "test-access-token" not in str(error.value)