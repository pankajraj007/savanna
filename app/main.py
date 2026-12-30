from collections.abc import AsyncIterator
import asyncio
import json
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from openai import APITimeoutError
from pydantic import BaseModel, Field

from app.agent.graph import run_agent, stream_agent_tokens
from app.portfolio import (
    PortfolioAuthenticationError,
    PortfolioNotConfiguredError,
    PortfolioUnavailableError,
)
from app.portfolio_store import (
    PortfolioDatabaseNotConfiguredError,
    PortfolioDatabaseUnavailableError,
    PortfolioSnapshotNotFoundError,
    get_latest_portfolio,
    refresh_portfolio_from_zerodha,
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="TalkToBroker",
    description="A local, read-only browser research agent powered by LM Studio and LangGraph.",
    version="0.1.0",
)
app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).parent / "static"),
    name="static",
)


class AgentRequest(BaseModel):
    task: str = Field(min_length=1, max_length=8_000)
    start_url: str | None = Field(default=None, max_length=2_000)


class AgentResponse(BaseModel):
    answer: str


@app.get("/", include_in_schema=False)
async def index() -> FileResponse:
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
async def favicon() -> Response:
    return Response(status_code=204)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/portfolio")
async def portfolio() -> dict[str, object]:
    try:
        return await asyncio.to_thread(get_latest_portfolio)
    except PortfolioSnapshotNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except PortfolioDatabaseNotConfiguredError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except PortfolioDatabaseUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@app.post("/api/portfolio/refresh")
async def refresh_portfolio() -> dict[str, object]:
    try:
        return await asyncio.to_thread(refresh_portfolio_from_zerodha)
    except PortfolioNotConfiguredError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except PortfolioAuthenticationError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error
    except PortfolioUnavailableError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except PortfolioDatabaseNotConfiguredError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except PortfolioDatabaseUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@app.post("/agent/run", response_model=AgentResponse)
async def run(request: AgentRequest) -> AgentResponse:
    try:
        answer = await run_agent(request.task, request.start_url)
    except (APITimeoutError, TimeoutError) as error:
        logger.warning("Agent request timed out", exc_info=True)
        raise HTTPException(
            status_code=504,
            detail="The response took too long. Try a shorter question or increase LLM_REQUEST_TIMEOUT.",
        ) from error
    except Exception as error:
        logger.exception("Agent request failed")
        raise HTTPException(
            status_code=502,
            detail="The agent could not complete the request. Check that LM Studio's local server is running and the configured model is loaded.",
        ) from error
    return AgentResponse(answer=answer)


@app.post("/agent/stream", response_class=StreamingResponse)
async def stream(request: AgentRequest) -> StreamingResponse:
    async def events() -> AsyncIterator[str]:
        try:
            async for token in stream_agent_tokens(request.task, request.start_url):
                yield f"data: {json.dumps({'type': 'token', 'text': token})}\n\n"
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
        except (APITimeoutError, TimeoutError):
            logger.warning("Agent request timed out", exc_info=True)
            payload = {
                "type": "error",
                "detail": "The response took too long. Try a shorter question or increase LLM_REQUEST_TIMEOUT.",
            }
            yield f"data: {json.dumps(payload)}\n\n"
        except Exception:
            logger.exception("Agent request failed")
            payload = {
                "type": "error",
                "detail": "The agent could not complete the request. Check that LM Studio's local server is running and the configured model is loaded.",
            }
            yield f"data: {json.dumps(payload)}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
