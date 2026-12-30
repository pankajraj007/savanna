# TalkToBroker

TalkToBroker combines a Zerodha portfolio dashboard with a local AI research assistant. Review your latest saved holdings and performance, sync updated account data to PostgreSQL on demand, and ask questions about your portfolio or public webpages using a Qwen model running locally through LM Studio or Ollama. Web research is read-only: TalkToBroker reads public page text but cannot log in, interact with forms, or place trades.

## Requirements

- Python 3.11 or newer
- [uv](https://docs.astral.sh/uv/)
- Either LM Studio with Qwen3-VL loaded and its local server enabled, or Ollama with Qwen3-VL pulled locally
- Playwright's Chromium browser

## Setup

From the project root:

1. Choose and start **one** local model server using the instructions below. Keep the server running while using TalkToBroker.
2. Configure `.env` (it is ignored by Git): use `.env.lmstudio.example` for LM Studio or `.env.ollama.example` for Ollama. Add Zerodha credentials only if you want to sync a portfolio.
3. Install project dependencies: `uv sync --group dev`
4. Install Chromium: `uv run playwright install chromium`
5. Start TalkToBroker: `uv run uvicorn app.main:app --reload`. Keep this terminal running.
6. Open `http://127.0.0.1:8000` in a web browser. Enter a question, optionally add a public webpage URL, then select **Ask TalkToBroker**. The answer will appear on the page.

The interactive API documentation is at `http://127.0.0.1:8000/docs`. To stop TalkToBroker, press Ctrl+C in the terminal running it. Keep the chosen model server running too.

The portfolio dashboard reads its saved snapshot from PostgreSQL. To use it, configure and start the local database as described in [db/README.md](db/README.md); the app can still serve research questions without a saved portfolio. Select **Sync from Zerodha** only when you want to fetch current holdings and prices; each successful sync appends a historical snapshot. Portfolio answers also read the saved snapshot and never contact Zerodha.

For portfolio syncs, set `ZERODHA_API_KEY` and `ZERODHA_ACCESS_TOKEN` in `.env`. The API secret is needed only to generate an access token. To obtain one, set `ZERODHA_API_KEY` and `ZERODHA_API_SECRET` in `.env`, then run `uv run python app/get_token.py` and follow the prompts. Copy the printed access token into `.env` as `ZERODHA_ACCESS_TOKEN`. Access tokens expire and must be renewed through Zerodha. TalkToBroker reports expired-token errors without logging or displaying credentials.

### PostgreSQL analytics and knowledge graph starter

The schema and local Docker Compose service are documented in [db/README.md](db/README.md). It currently includes portfolio snapshots, instrument entities, and analytics views; news and broader knowledge-graph tables can be added when those features are implemented.

### LM Studio

1. Install and open [LM Studio](https://lmstudio.ai/), then download a Qwen3-VL model in the **Discover** tab.
2. Load the model and start the local server from LM Studio's **Developer** tab. The default server address is `http://localhost:1234/v1`.
3. Use the LM Studio values from `.env.lmstudio.example`. Set `LM_STUDIO_MODEL` to the model identifier shown by the server if it differs from the example.
4. Leave LM Studio and its local server running while TalkToBroker is in use.

### Ollama

1. Install [Ollama](https://ollama.com/download) and open the Ollama app. On macOS, the app can keep the Ollama service running in the background.
2. Download Qwen3-VL once: `ollama pull qwen3-vl:8b`.
3. Make sure the Ollama service is running. If it is not already running from the app, start it in a separate terminal with `ollama serve` and leave that terminal open. The default API address is `http://localhost:11434/v1`.
4. Copy `.env.ollama.example` to `.env`.
5. Leave the Ollama service running while TalkToBroker is in use. Ollama loads the model when TalkToBroker first sends a request.

## API

- `GET /health` — service health check.
- `GET /api/portfolio` — read the latest saved PostgreSQL portfolio snapshot; does not contact Zerodha.
- `POST /api/portfolio/refresh` — explicitly fetch holdings from Zerodha and save a new snapshot. If sync fails and a snapshot exists, returns the saved snapshot with a warning.
- `POST /agent/run` — run a research task. JSON body: `{"task":"Summarize this page","start_url":"https://example.com"}`. `start_url` is optional.
- `POST /agent/stream` — same request body, with the answer streamed as server-sent events.

The webpage at `/` shows the saved portfolio and lets you explicitly sync it. You can also ask questions there and optionally provide a public webpage URL; answers stream into the page.

Example request:

```sh
curl -X POST http://127.0.0.1:8000/agent/run \
  -H 'Content-Type: application/json' \
  -d '{"task":"Summarize the main points","start_url":"https://example.com"}'
```

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `LM_STUDIO_BASE_URL` | `http://localhost:1234/v1` | Local OpenAI-compatible endpoint; Ollama uses `http://localhost:11434/v1` |
| `LM_STUDIO_MODEL` | `qwen3-vl-8b-instruct` | Model identifier; Ollama example uses `qwen3-vl:8b` |
| `LM_STUDIO_API_KEY` | `lm-studio` | Local API key placeholder; Ollama uses `ollama` |
| `LLM_REQUEST_TIMEOUT` | `600` | Model request timeout, in seconds |
| `AGENT_MAX_PAGE_CHARS` | `4000` | Maximum extracted page text |
| `BROWSER_TIMEOUT_MS` | `20000` | Browser navigation/text timeout |
| `ZERODHA_API_KEY` | — | Kite Connect API key |
| `ZERODHA_API_SECRET` | — | Kite Connect API secret (keep private; used to generate access tokens) |
| `ZERODHA_ACCESS_TOKEN` | — | Current Kite Connect access token |

## Tests

Run `uv run pytest`.

## Safety

Page content is untrusted input. The agent only reads public HTTP(S) pages, blocks local/private/reserved network destinations (including redirects and subresources), and disables JavaScript. Do not expose this API to untrusted networks without adding authentication, rate limits, and stricter URL allowlisting. The agent sends prompts only to the configured local model endpoint. Zerodha credentials are loaded from `.env`, which is excluded by `.gitignore`; portfolio requests are read-only and never place orders.
