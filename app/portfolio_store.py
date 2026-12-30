from datetime import UTC, datetime
import logging
from typing import Any

import psycopg
from psycopg.rows import dict_row

from app.config import get_settings
from app.portfolio import (
    PortfolioAuthenticationError,
    PortfolioNotConfiguredError,
    PortfolioUnavailableError,
    fetch_portfolio,
)

logger = logging.getLogger(__name__)


class PortfolioDatabaseNotConfiguredError(Exception):
    """Raised when PostgreSQL credentials are missing."""


class PortfolioDatabaseUnavailableError(Exception):
    """Raised when portfolio history cannot be read from or written to PostgreSQL."""


class PortfolioSnapshotNotFoundError(Exception):
    """Raised when no portfolio snapshot has been saved yet."""


def _as_float(value: Any) -> float:
    return float(value or 0)


def _read_snapshot(connection: psycopg.Connection[Any], snapshot_id: int) -> dict[str, Any]:
    summary = connection.execute(
        """
        SELECT captured_at, currency, total_investment, current_value, profit_loss, return_percent
        FROM v_portfolio_snapshot_summary
        WHERE snapshot_id = %s
        """,
        (snapshot_id,),
    ).fetchone()
    if summary is None:
        raise PortfolioDatabaseUnavailableError("The saved portfolio snapshot could not be read.")

    rows = connection.execute(
        """
         SELECT e.canonical_name AS instrument_name, i.trading_symbol, i.exchange, i.isin,
             hs.quantity, hs.t1_quantity, hs.total_quantity, hs.average_price,
             hs.last_price, hs.investment, hs.market_value, hs.profit_loss, hs.roi_percent
        FROM holding_snapshots AS hs
        JOIN instruments AS i ON i.entity_id = hs.instrument_entity_id
        JOIN kg_entities AS e ON e.entity_id = i.entity_id
        WHERE hs.snapshot_id = %s
        ORDER BY hs.market_value DESC, i.trading_symbol
        """,
        (snapshot_id,),
    ).fetchall()
    holdings = [
        {
            "name": row["instrument_name"],
            "symbol": row["trading_symbol"],
            "exchange": row["exchange"],
            "isin": row["isin"],
            "quantity": _as_float(row["total_quantity"]),
            "settled_quantity": _as_float(row["quantity"]),
            "t1_quantity": _as_float(row["t1_quantity"]),
            "average_price": _as_float(row["average_price"]),
            "current_price": _as_float(row["last_price"]),
            "investment": _as_float(row["investment"]),
            "market_value": _as_float(row["market_value"]),
            "profit_loss": _as_float(row["profit_loss"]),
            "profit_loss_percent": _as_float(row["roi_percent"]),
        }
        for row in rows
    ]
    captured_at = summary["captured_at"]
    return {
        "holdings": holdings,
        "summary": {
            "total_investment": _as_float(summary["total_investment"]),
            "current_value": _as_float(summary["current_value"]),
            "profit_loss": _as_float(summary["profit_loss"]),
            "return_percent": _as_float(summary["return_percent"]),
        },
        "refreshed_at": captured_at.astimezone(UTC).isoformat(),
        "currency": summary["currency"].strip(),
        "cache_policy": "stored_snapshot",
    }


def _store_snapshot(
    connection: psycopg.Connection[Any],
    account_id: int,
    live_portfolio: dict[str, Any],
) -> int:
    snapshot = connection.execute(
        """
        INSERT INTO portfolio_snapshots (account_id, captured_at, source, currency)
        VALUES (%s, %s, 'kite_connect', %s)
        RETURNING snapshot_id
        """,
        (account_id, datetime.now(UTC), live_portfolio.get("currency", "INR")),
    ).fetchone()
    snapshot_id = snapshot["snapshot_id"]

    for holding in live_portfolio["holdings"]:
        exchange = str(holding.get("exchange") or "NSE").strip().upper()
        symbol = str(holding["symbol"]).strip().upper()
        normalized_name = f"{exchange}:{symbol}".lower()
        entity = connection.execute(
            """
            INSERT INTO kg_entities (entity_type, canonical_name, normalized_name, identifiers)
            VALUES ('instrument', %s, %s, %s)
            ON CONFLICT (entity_type, normalized_name)
            DO UPDATE SET canonical_name = EXCLUDED.canonical_name
            RETURNING entity_id
            """,
            (
                str(holding.get("name") or symbol),
                normalized_name,
                psycopg.types.json.Jsonb(
                    {"exchange": exchange, "trading_symbol": symbol, "isin": holding.get("isin")}
                ),
            ),
        ).fetchone()
        instrument = connection.execute(
            """
            INSERT INTO instruments (entity_id, exchange, trading_symbol, isin)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (exchange, trading_symbol)
            DO UPDATE SET isin = EXCLUDED.isin, is_active = TRUE
            RETURNING entity_id
            """,
            (entity["entity_id"], exchange, symbol, holding.get("isin")),
        ).fetchone()
        connection.execute(
            """
            INSERT INTO holding_snapshots (
                snapshot_id, instrument_entity_id, quantity, t1_quantity,
                average_price, last_price
            ) VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                snapshot_id,
                instrument["entity_id"],
                holding.get("settled_quantity", holding["quantity"]),
                holding.get("t1_quantity", 0),
                holding["average_price"],
                holding["current_price"],
            ),
        )
    return snapshot_id


def _connection_settings():
    settings = get_settings()
    if settings.postgres_password is None or not settings.postgres_password.get_secret_value():
        raise PortfolioDatabaseNotConfiguredError(
            "Set POSTGRES_PASSWORD in the local .env.postgres file and restart TalkToBroker."
        )
    return settings


def _connect(settings):
    return psycopg.connect(
        host=settings.postgres_host,
        port=settings.postgres_port,
        dbname=settings.postgres_db,
        user=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        connect_timeout=5,
        row_factory=dict_row,
    )


def _get_or_create_account(connection: psycopg.Connection[Any]) -> int:
    account = connection.execute(
        """
        SELECT account_id
        FROM portfolio_accounts
        WHERE provider = 'zerodha' AND display_name = 'Primary portfolio'
        ORDER BY account_id
        LIMIT 1
        FOR UPDATE
        """
    ).fetchone()
    if account is None:
        account = connection.execute(
            """
            INSERT INTO portfolio_accounts (provider, display_name)
            VALUES ('zerodha', 'Primary portfolio')
            RETURNING account_id
            """
        ).fetchone()
    return account["account_id"]


def get_latest_portfolio() -> dict[str, Any]:
    """Read the most recently saved portfolio snapshot; never contact Zerodha."""
    settings = _connection_settings()
    try:
        with _connect(settings) as connection:
            saved = connection.execute(
                """
                SELECT ps.snapshot_id
                FROM portfolio_snapshots AS ps
                JOIN portfolio_accounts AS pa ON pa.account_id = ps.account_id
                WHERE pa.provider = 'zerodha' AND pa.display_name = 'Primary portfolio'
                ORDER BY ps.captured_at DESC, ps.snapshot_id DESC
                LIMIT 1
                """
            ).fetchone()
            if saved is None:
                raise PortfolioSnapshotNotFoundError(
                    "No portfolio snapshot is saved yet. Select ‘Sync from Zerodha’ to load one."
                )
            return _read_snapshot(connection, saved["snapshot_id"])
    except (PortfolioSnapshotNotFoundError, PortfolioDatabaseNotConfiguredError):
        raise
    except psycopg.Error as error:
        logger.exception("Portfolio database read failed")
        raise PortfolioDatabaseUnavailableError(
            "Could not read the saved portfolio from PostgreSQL. Check that the database is running and the schema is applied."
        ) from error


def refresh_portfolio_from_zerodha() -> dict[str, Any]:
    """Fetch from Kite only when explicitly requested, then append a new snapshot."""
    settings = _connection_settings()
    try:
        live_portfolio = fetch_portfolio()
    except (
        PortfolioNotConfiguredError,
        PortfolioAuthenticationError,
        PortfolioUnavailableError,
    ) as sync_error:
        try:
            saved_portfolio = get_latest_portfolio()
        except PortfolioSnapshotNotFoundError:
            raise sync_error
        saved_portfolio["sync_warning"] = (
            f"Zerodha sync failed: {sync_error} Showing saved portfolio data last updated at "
            f"{saved_portfolio['refreshed_at']}."
        )
        return saved_portfolio

    try:
        with _connect(settings) as connection:
            with connection.transaction():
                connection.execute("SELECT pg_advisory_xact_lock(%s)", (741829106382,))
                account_id = _get_or_create_account(connection)
                snapshot_id = _store_snapshot(connection, account_id, live_portfolio)
                return _read_snapshot(connection, snapshot_id)
    except (
        PortfolioNotConfiguredError,
        PortfolioAuthenticationError,
        PortfolioUnavailableError,
        PortfolioDatabaseNotConfiguredError,
        PortfolioDatabaseUnavailableError,
    ):
        raise
    except psycopg.Error as error:
        logger.exception("Portfolio database refresh failed")
        raise PortfolioDatabaseUnavailableError(
            "Could not save the Zerodha portfolio to PostgreSQL. Check that the database is running and the schema is applied."
        ) from error
