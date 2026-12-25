from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.language_models.chat_models import BaseChatModel
from pydantic import PrivateAttr

from app.agent.graph import run_agent, stream_agent_tokens


class FakeModel(BaseChatModel):
    _answer: str = PrivateAttr(default="A mocked answer.")
    _calls: int = PrivateAttr(default=0)
    _system_prompt: str = PrivateAttr(default="")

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
    assert "Your name is Savanna" in model._system_prompt
    assert "bye Savanna" in model._system_prompt


async def test_graph_streams_model_text_chunks() -> None:
    model = FakeModel()
    tokens = [token async for token in stream_agent_tokens("Hi", model=model)]
    assert "".join(tokens) == "A mocked answer."
