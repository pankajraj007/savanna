# Savanna

A local-first Qwen-powered browser research agent built with FastAPI, LangGraph, Qwen3-VL-8B-Instruct through LM Studio, and Playwright. The browser capability is read-only: it extracts page text and does not click, submit forms, authenticate, transact, or perform destructive actions.

## Requirements

- Python 3.11 or newer
- [uv](https://docs.astral.sh/uv/)
- LM Studio with your Qwen3-VL-8B-Instruct model loaded and its local server enabled
- Playwright's Chromium browser

## Setup

From the project root:

1. In LM Studio, load your downloaded Qwen3-VL-8B-Instruct model and start the local server (the default API address is `http://localhost:1234/v1`).
2. Copy `.env.example` to `.env`. Set `LM_STUDIO_MODEL` to the model identifier displayed by your LM Studio server if it differs from the default.
3. Install project dependencies: `uv sync --group dev`
4. Install Chromium: `uv run playwright install chromium`
5. Start the API: `uv run uvicorn app.main:app --reload`

The webpage is available at `http://127.0.0.1:8000`; interactive API documentation is at `/docs`.

## API

- `GET /health` — service health check.
- `POST /agent/run` — run a research task. JSON body: `{"task":"Summarize this page","start_url":"https://example.com"}`. `start_url` is optional.
- `POST /agent/stream` — same request body, with the answer streamed as server-sent events.

You can also ask questions from the webpage at `/`. Enter a question, optionally add a public webpage URL, then choose **Ask Savanna**. The answer appears below the form as it is generated.

Example request:

```sh
curl -X POST http://127.0.0.1:8000/agent/run \
  -H 'Content-Type: application/json' \
  -d '{"task":"Summarize the main points","start_url":"https://example.com"}'
```

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `LM_STUDIO_BASE_URL` | `http://localhost:1234/v1` | LM Studio OpenAI-compatible API endpoint |
| `LM_STUDIO_MODEL` | `qwen3-vl-8b-instruct` | Model identifier served by LM Studio |
| `LM_STUDIO_API_KEY` | `lm-studio` | Local API key placeholder; change if LM Studio authentication is enabled |
| `LLM_REQUEST_TIMEOUT` | `600` | Model request timeout, in seconds |
| `AGENT_MAX_PAGE_CHARS` | `12000` | Maximum extracted page text |
| `BROWSER_TIMEOUT_MS` | `20000` | Browser navigation/text timeout |

## Tests

Run `uv run pytest`.

## Safety

Page content is untrusted input. The agent only reads public HTTP(S) pages, blocks local/private/reserved network destinations (including redirects and subresources), and disables JavaScript. Do not expose this API to untrusted networks without adding authentication, rate limits, and stricter URL allowlisting. The agent sends prompts only to the configured local LM Studio endpoint.
