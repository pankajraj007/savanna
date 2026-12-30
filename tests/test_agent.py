import json

from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.language_models.chat_models import BaseChatModel
from pydantic import PrivateAttr

from app.agent.graph import run_agent, stream_agent_tokens


class FakeModel(BaseChatModel):
    _answer: str = PrivateAttr(default="A mocked answer.")
    _calls: int = PrivateAttr(default=0)
    _system_prompt: str = PrivateAttr(default="")
    _bound_tool_names: list[str] = PrivateAttr(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "test-fake"

    def _generate(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        raise NotImplementedError("The agent uses async invocation in this test.")

    async def _agenerate(self, messages, **kwargs):  # type: ignore[no-untyped-def]
        from langchain_core.outputs import ChatGeneration, ChatResult

        self._calls += 1
        self._system_prompt = str(messages[0].content)
        answer = self._answer if self._calls == 1 else ""
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=answer))])

    async def _astream(self, messages, **kwargs):  # type: ignore[no-untyped-def]
        from langchain_core.outputs import ChatGenerationChunk

        self._calls += 1
        self._system_prompt = str(messages[0].content)
        answer = self._answer if self._calls == 1 else ""
        for part in (answer[:7], answer[7:]):
            if part:
                yield ChatGenerationChunk(message=AIMessageChunk(content=part))

    def bind_tools(self, tools, **kwargs):  # type: ignore[no-untyped-def]
        self._bound_tool_names = [tool.name for tool in tools]
        return self


async def test_graph_returns_mocked_answer_without_browser() -> None:
    model = FakeModel()
    answer = await run_agent("Summarize the request", model=model)
    assert answer == "A mocked answer."
    assert model._calls == 1


async def test_greeting_returns_the_initial_model_answer() -> None:
    model = FakeModel()
    answer = await run_agent("Hi", model=model)
    assert answer == "A mocked answer."
    assert model._calls == 1
    assert "You are TalkToBroker" in model._system_prompt
    assert "greetings and goodbyes" in model._system_prompt


async def test_graph_streams_model_text_chunks() -> None:
    model = FakeModel()
    tokens = [token async for token in stream_agent_tokens("Hi", model=model)]
    assert "".join(tokens) == "A mocked answer."


def test_portfolio_tool_compacts_repeated_holding_keys() -> None:
    from app.agent.tools import _compact_portfolio

    snapshot = {
        "refreshed_at": "2026-12-29T10:00:00+00:00",
        "currency": "INR",
        "summary": {"total_investment": 1000, "current_value": 1200},
        "holdings": [
            {
                "exchange": "NSE",
                "symbol": "ACME",
                "name": "Acme Limited",
                "quantity": 2,
                "settled_quantity": 1,
                "t1_quantity": 1,
                "isin": "TEST-ISIN",
                "average_price": 500,
                "current_price": 600,
                "investment": 1000,
                "market_value": 1200,
                "profit_loss": 200,
                "profit_loss_percent": 20,
            }
        ],
    }

    compact = json.loads(_compact_portfolio(snapshot))

    assert compact["as_of"] == snapshot["refreshed_at"]
    assert compact["holding_columns"] == [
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
    ]
    assert compact["holdings"] == [
        ["NSE", "ACME", "Acme Limited", 2, 500, 600, 1000, 1200, 200, 20]
    ]
    assert "TEST-ISIN" not in _compact_portfolio(snapshot)
    assert len(_compact_portfolio(snapshot)) < len(json.dumps(snapshot, separators=(",", ":")))


def test_graph_registers_zerodha_portfolio_tool() -> None:
    from app.agent.graph import build_graph

    model = FakeModel()
    build_graph(model)

    assert "get_saved_portfolio" in model._bound_tool_names
