import asyncio
import ipaddress
import json
import socket
from typing import Any
from urllib.parse import urlsplit

from langchain_core.tools import tool
from playwright.async_api import Route, async_playwright

from app.config import get_settings
from app.portfolio_store import (
    PortfolioDatabaseNotConfiguredError,
    PortfolioDatabaseUnavailableError,
    PortfolioSnapshotNotFoundError,
    get_latest_portfolio,
)

_PORTFOLIO_COLUMNS = (
    "exchange",
    "symbol",
    "name",
    "quantity",
    "average_price",
    "current_price",
    "investment",
    "market_value",
    "profit_loss",
    "profit_loss_percent",
)


def _compact_portfolio(snapshot: dict[str, Any]) -> str:
    """Encode portfolio rows with one shared column list instead of repeating keys."""
    compact = {
        "as_of": snapshot.get("refreshed_at"),
        "currency": snapshot.get("currency", "INR"),
        "summary": snapshot.get("summary", {}),
        "holding_columns": _PORTFOLIO_COLUMNS,
        "holdings": [
            [holding.get(column) for column in _PORTFOLIO_COLUMNS]
            for holding in snapshot.get("holdings", [])
        ],
    }
    return json.dumps(compact, separators=(",", ":"), ensure_ascii=False)


def _check_url_syntax(url: str) -> tuple[str, int]:
    try:
        parsed = urlsplit(url.strip())
        if parsed.scheme not in {"http", "https"}:
            raise ValueError("Only http and https URLs are allowed.")
        if not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Provide a public URL without embedded credentials.")
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        if port not in {80, 443}:
            raise ValueError("Only standard HTTP and HTTPS ports are allowed.")
        host = parsed.hostname.rstrip(".").lower()
        if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
            raise ValueError("Local network hosts are not allowed.")
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return host, port
        if not address.is_global:
            raise ValueError("Private or reserved IP addresses are not allowed.")
        return host, port
    except ValueError as error:
        raise ValueError(f"Invalid or unsafe URL: {error}") from error


async def validate_public_url(url: str) -> None:
    """Reject local/private destinations, including hostnames resolving to them."""
    host, port = _check_url_syntax(url)
    try:
        addresses = await asyncio.get_running_loop().getaddrinfo(
            host, port, type=socket.SOCK_STREAM
        )
    except socket.gaierror as error:
        raise ValueError("The URL host could not be resolved.") from error

    resolved = {ipaddress.ip_address(result[4][0]) for result in addresses}
    if not resolved or any(not address.is_global for address in resolved):
        raise ValueError("The URL host resolves to a private or reserved address.")


@tool
async def read_webpage(url: str) -> str:
    """Read the visible text of one public webpage. This tool cannot click or submit forms."""
    settings = get_settings()
    await validate_public_url(url)

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        context = await browser.new_context(java_script_enabled=False)

        async def guard_request(route: Route) -> None:
            request_url = route.request.url
            try:
                await validate_public_url(request_url)
            except ValueError:
                await route.abort("blockedbyclient")
                return
            await route.continue_()

        await context.route("**/*", guard_request)
        page = await context.new_page()
        try:
            await page.goto(
                url,
                wait_until="domcontentloaded",
                timeout=settings.browser_timeout_ms,
            )
            text = await page.locator("body").inner_text(timeout=settings.browser_timeout_ms)
            return text[: settings.agent_max_page_chars].strip() or "The page contained no readable text."
        finally:
            await browser.close()


@tool
def get_saved_portfolio() -> str:
    """Read a compact latest PostgreSQL portfolio snapshot; does not contact Zerodha."""
    try:
        return _compact_portfolio(get_latest_portfolio())
    except PortfolioSnapshotNotFoundError as error:
        return f"No saved portfolio snapshot: {error}"
    except PortfolioDatabaseNotConfiguredError as error:
        return f"Portfolio database is not configured: {error}"
    except PortfolioDatabaseUnavailableError as error:
        return f"Portfolio database unavailable: {error}"
