# TalkToBroker workflow

TalkToBroker is a local-first question-answering agent. The webpage sends a question and an optional public URL to the FastAPI backend. LangGraph asks the configured Qwen model served by LM Studio for a response. If the model requests page content, the graph reads it with a read-only Playwright tool and returns the extracted text to the model before producing the answer.

## Request and agent flow

```mermaid
flowchart TD
    U[User enters a question<br/>and optional URL] --> UI[ TalkToBroker webpage ]
    UI -->|POST /agent/stream| API[FastAPI validates request]
    API --> INIT[stream_agent_tokens adds TalkToBroker system prompt<br/>and user question]
    INIT --> GRAPH((LangGraph START))
    GRAPH --> RESEARCH[Research node<br/>call model with read_webpage tool]
    RESEARCH --> LM[LM Studio local API<br/>Qwen3-VL model]
    LM --> DECIDE{Did model request<br/>a tool?}
    DECIDE -->|No| FINISH((Graph finished))
    DECIDE -->|Yes: read_webpage| TOOL[LangGraph ToolNode]
    TOOL --> VALIDATE{URL is HTTP/S,<br/>public and allowed?}
    VALIDATE -->|No| BLOCK[Reject unsafe URL]
    VALIDATE -->|Yes| BROWSER[Launch headless Chromium<br/>JavaScript disabled]
    BROWSER --> GUARD[Check every request and redirect<br/>against private/local addresses]
    GUARD --> PAGE[Read visible page text<br/>truncate to configured limit]
    PAGE --> CLEANUP[Close browser]
    CLEANUP --> RESEARCH
    BLOCK --> RESEARCH
    RESEARCH -->|Portfolio question| PORTFOLIO[Kite Connect portfolio tool<br/>holdings + LTP]
    PORTFOLIO --> ZERODHA[Zerodha Kite Connect API]
    ZERODHA --> RESEARCH
    LM -->|text chunks| SSE[Server-sent events]
    SSE --> UI[Append text chunks as received]
    FINISH --> DONE[Send completion event]
```

## API error handling

```mermaid
flowchart LR
    REQUEST[POST /agent/stream] --> RUN[Run LangGraph agent]
    RUN -->|Success| OK[Stream answer tokens and done event]
    RUN -->|Model or agent timeout| TIMEOUT[Stream timeout error event]
    RUN -->|Other exception| FAILED[Stream generic error event<br/>details logged by server]
```

## Safety and configuration

- The browser tool only reads page text. It does not click, submit forms, sign in, purchase, or perform destructive actions.
- Page text is untrusted input; model instructions say to treat it as evidence, not instructions.
- Only public HTTP/HTTPS destinations on standard ports are allowed. Local/private/reserved IPs are blocked, including for subresources and redirects.
- JavaScript is disabled in the browser context.
- LM Studio endpoint/model, request timeout, page-text limit, and browser timeout are configurable through environment variables. See `.env.lmstudio.example`, `.env.ollama.example`, and the settings in `app/config.py`.
- Zerodha portfolio requests use the API key and current access token from the ignored `.env`; token errors are surfaced without exposing credential values.

## Main implementation

- `app/static/index.html`, `app/static/app.js`, and `app/static/styles.css` — portfolio dashboard and question/chat interface.
- `app/main.py` — FastAPI routes and API error handling.
- `app/agent/graph.py` — LangGraph state, model calls, and tool routing.
- `app/agent/tools.py` — URL validation, read-only Playwright page reader, and Zerodha portfolio tool.
- `app/portfolio.py` — Kite Connect holdings/LTP retrieval and portfolio calculations.
