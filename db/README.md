# TalkToBroker PostgreSQL starter

The starter schema currently contains only the tables used by the portfolio dashboard and portfolio snapshot history. It does not store Kite API credentials. News ingestion and broader knowledge-graph tables can be added when those features are implemented.

## Tables

| Table | Purpose |
| --- | --- |
| `kg_entities` | Canonical company, instrument, sector, industry, person, topic, and index nodes. |
| `instruments` | Exchange, symbol, ISIN, type, and currency for tradable instruments; one-to-one with an instrument entity. ISIN is indexed for lookup but may appear on multiple exchange listings. |
| `portfolio_accounts` | Non-secret account labels and provider metadata. |
| `portfolio_snapshots` | Timestamped portfolio fetches; append a row per captured snapshot. |
| `holding_snapshots` | Per-instrument quantities and prices for each snapshot; investment, market value, P/L, and ROI are generated columns. |

## Views

- `v_latest_portfolio_holdings` — holdings from the most recent snapshot per account.
- `v_portfolio_snapshot_summary` — aggregate value, P/L, and return for every snapshot.
- `v_latest_portfolio_summary` — latest summary per account.
- `v_schema_inventory` — table/view column names and types for inspection.

## Create a local database

1. Copy `.env.postgres.example` to `.env.postgres` and replace the placeholder password with a long random password. `.env.postgres` is ignored by Git.
2. Start Docker Desktop, then run from the project root:

   ```sh
   docker compose --env-file .env.postgres up -d postgres
   ```

The `savanna_postgres_data` Docker volume persists the database. The schema file is applied automatically only when that volume is first initialized. To apply schema changes to an existing database, run the SQL file explicitly with `psql`; do not remove the volume to apply migrations.

To apply the current idempotent schema file to an already-running database:

```sh
docker compose --env-file .env.postgres exec -T postgres psql -U savanna -d savanna < db/schema.sql
```

## Inspect the created tables and views

With the example's default user/database names:

```sh
docker compose --env-file .env.postgres exec -T postgres psql -U savanna -d savanna -c '\dt'
docker compose --env-file .env.postgres exec -T postgres psql -U savanna -d savanna -c '\dv'
docker compose --env-file .env.postgres exec -T postgres psql -U savanna -d savanna -c "SELECT table_name, table_type, ordinal_position, column_name, data_type, is_nullable FROM v_schema_inventory ORDER BY table_type, table_name, ordinal_position;"
```

## Relationship overview

```mermaid
erDiagram
    KG_ENTITIES ||--o| INSTRUMENTS : describes
    PORTFOLIO_ACCOUNTS ||--o{ PORTFOLIO_SNAPSHOTS : captured_as
    PORTFOLIO_SNAPSHOTS ||--o{ HOLDING_SNAPSHOTS : contains
    INSTRUMENTS ||--o{ HOLDING_SNAPSHOTS : prices
```

The dashboard and Qwen portfolio tool read the latest saved PostgreSQL snapshot. They never contact Kite on page load or when answering a portfolio question. The **Sync from Zerodha** button explicitly fetches a new snapshot; each successful sync is appended for historical comparisons. If sync fails and a saved snapshot exists, TalkToBroker returns that snapshot with a warning and its last-updated timestamp. The application reads `POSTGRES_*` values from the project `.env.postgres`, so restart Uvicorn after changing those settings. For exact financial calculations, query the numeric tables/views with SQL and send Qwen only the small result set plus its timestamp.
