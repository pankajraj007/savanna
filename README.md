# Savanna

A local-first Qwen-powered browser research agent built with FastAPI, LangGraph, Qwen3-VL, a local OpenAI-compatible model server (LM Studio or Ollama), and Playwright. The browser capability is read-only: it extracts page text and does not click, submit forms, authenticate, transact, or perform destructive actions.

## Requirements

- Python 3.11 or newer
- [uv](https://docs.astral.sh/uv/)
- Either LM Studio with Qwen3-VL loaded and its local server enabled, or Ollama with Qwen3-VL pulled locally
- Playwright's Chromium browser

## Setup

From the project root:

1. Choose and start **one** local model server using the instructions below. Keep the server running while using Savanna.
2. Copy the matching environment example to `.env`:
   - LM Studio: `cp .env.example .env`
   - Ollama: `cp .env.ollama.example .env`
3. Install project dependencies: `uv sync --group dev`
4. Install Chromium: `uv run playwright install chromium`
5. Start Savanna: `uv run uvicorn app.main:app --reload`. Keep this terminal running.
6. Open `http://127.0.0.1:8000` in a web browser. Enter a question, optionally add a public webpage URL, then select **Ask Savanna**. The answer will appear on the page.

The interactive API documentation is at `http://127.0.0.1:8000/docs`. To stop Savanna, press Ctrl+C in the terminal running it. Keep the chosen model server running too.

### LM Studio

1. Install and open [LM Studio](https://lmstudio.ai/), then download a Qwen3-VL model in the **Discover** tab.
2. Load the model and start the local server from LM Studio's **Developer** tab. The default server address is `http://localhost:1234/v1`.
3. Copy `.env.example` to `.env`. Set `LM_STUDIO_MODEL` to the model identifier shown by the server if it differs from the example.
4. Leave LM Studio and its local server running while Savanna is in use.

### Ollama

1. Install [Ollama](https://ollama.com/download) and open the Ollama app. On macOS, the app can keep the Ollama service running in the background.
2. Download Qwen3-VL once: `ollama pull qwen3-vl:8b`.
3. Make sure the Ollama service is running. If it is not already running from the app, start it in a separate terminal with `ollama serve` and leave that terminal open. The default API address is `http://localhost:11434/v1`.
4. Copy `.env.ollama.example` to `.env`.
5. Leave the Ollama service running while Savanna is in use. Ollama loads the model when Savanna first sends a request.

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
| `LM_STUDIO_BASE_URL` | `http://localhost:1234/v1` | Local OpenAI-compatible endpoint; Ollama uses `http://localhost:11434/v1` |
| `LM_STUDIO_MODEL` | `qwen3-vl-8b-instruct` | Model identifier; Ollama example uses `qwen3-vl:8b` |
| `LM_STUDIO_API_KEY` | `lm-studio` | Local API key placeholder; Ollama uses `ollama` |
| `LLM_REQUEST_TIMEOUT` | `600` | Model request timeout, in seconds |
| `AGENT_MAX_PAGE_CHARS` | `12000` | Maximum extracted page text |
| `BROWSER_TIMEOUT_MS` | `20000` | Browser navigation/text timeout |

## Tests

Run `uv run pytest`.

## Safety

Page content is untrusted input. The agent only reads public HTTP(S) pages, blocks local/private/reserved network destinations (including redirects and subresources), and disables JavaScript. Do not expose this API to untrusted networks without adding authentication, rate limits, and stricter URL allowlisting. The agent sends prompts only to the configured local model endpoint.
