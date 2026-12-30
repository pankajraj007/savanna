from datetime import UTC, datetime
import logging
from typing import Any

from kiteconnect import KiteConnect
from kiteconnect.exceptions import KiteException, TokenException

from app.config import get_settings

logger = logging.getLogger(__name__)


class PortfolioNotConfiguredError(Exception):
    """Raised when the required Zerodha credentials are not configured."""


class PortfolioAuthenticationError(Exception):
    """Raised when Zerodha rejects or expires the configured access token."""


class PortfolioUnavailableError(Exception):
    """Raised when a current portfolio cannot safely be retrieved."""


def fetch_portfolio() -> dict[str, Any]:
    """Fetch current holdings and their latest prices from Kite Connect."""
    settings = get_settings()
    api_key = settings.zerodha_api_key.get_secret_value().strip() if settings.zerodha_api_key else ""
    access_token = (
        settings.zerodha_access_token.get_secret_value().strip()
        if settings.zerodha_access_token
        else ""
    )
    if not api_key or not access_token:
        raise PortfolioNotConfiguredError(
            "Set ZERODHA_API_KEY and ZERODHA_ACCESS_TOKEN in .env."
        )

    kite = KiteConnect(api_key=api_key)
    kite.set_access_token(access_token)

    try:
        raw_holdings = kite.holdings()
        positions = [
            holding
            for holding in raw_holdings
            if float(holding.get("quantity", 0) or 0) + float(holding.get("t1_quantity", 0) or 0) > 0
        ]
    except TokenException as error:
        raise PortfolioAuthenticationError(
            "Zerodha rejected the access token. Generate a fresh Kite access token and update .env."
        ) from error
    except KiteException as error:
        logger.warning("Kite Connect holdings retrieval failed (%s): %s", type(error).__name__, error)
        raise PortfolioUnavailableError(
            "Kite Connect could not return current holdings or prices. Check API access and try again."
        ) from error
    except (KeyError, TypeError, ValueError) as error:
        raise PortfolioUnavailableError(
            "Zerodha returned incomplete holding data. Try refreshing later."
        ) from error
    except Exception as error:
        raise PortfolioUnavailableError(
            "Kite Connect is temporarily unavailable. Check your network and try again."
        ) from error

    holdings: list[dict[str, Any]] = []
    try:
        for holding in positions:
            symbol = str(holding["tradingsymbol"])
            exchange = str(holding.get("exchange") or "NSE")
            settled_quantity = float(holding.get("quantity", 0) or 0)
            t1_quantity = float(holding.get("t1_quantity", 0) or 0)
            last_price = holding.get("last_price")
            if last_price is None:
                raise PortfolioUnavailableError(
                    "A current market price was unavailable for one or more holdings. "
                    "Try refreshing later."
                )

            quantity = settled_quantity + t1_quantity
            average_price = float(holding.get("average_price", 0) or 0)
            current_price = float(last_price)
            investment = quantity * average_price
            market_value = quantity * current_price
            profit_loss = market_value - investment
            holdings.append(
                {
                    "name": str(holding.get("company_name") or holding.get("name") or symbol),
                    "symbol": symbol,
                    "exchange": exchange,
                    "isin": holding.get("isin"),
                    "quantity": quantity,
                    "settled_quantity": settled_quantity,
                    "t1_quantity": t1_quantity,
                    "average_price": round(average_price, 2),
                    "current_price": round(current_price, 2),
                    "investment": round(investment, 2),
                    "market_value": round(market_value, 2),
                    "profit_loss": round(profit_loss, 2),
                    "profit_loss_percent": round(profit_loss / investment * 100, 2)
                    if investment
                    else 0.0,
                }
            )
    except PortfolioUnavailableError:
        raise
    except (KeyError, TypeError, ValueError) as error:
        raise PortfolioUnavailableError(
            "Zerodha returned incomplete holding data. Try refreshing later."
        ) from error

    total_investment = round(sum(item["investment"] for item in holdings), 2)
    current_value = round(sum(item["market_value"] for item in holdings), 2)
    total_profit_loss = round(current_value - total_investment, 2)
    return {
        "holdings": holdings,
        "summary": {
            "total_investment": total_investment,
            "current_value": current_value,
            "profit_loss": total_profit_loss,
            "return_percent": round(total_profit_loss / total_investment * 100, 2)
            if total_investment
            else 0.0,
        },
        "refreshed_at": datetime.now(UTC).isoformat(),
        "currency": "INR",
    }