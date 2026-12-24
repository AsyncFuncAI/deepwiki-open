"""Regression tests for adalflow 1.1.x compatibility (deepwiki-open #635, #657)."""

import asyncio
from types import SimpleNamespace


def test_litellm_client_constructs_with_adalflow_1_1(monkeypatch):
    """#635: LiteLLMClient must not forward kwargs removed from OpenAIClient."""
    from api.clients import LiteLLMClient

    monkeypatch.setenv("LITELLM_API_KEY", "dummy")
    monkeypatch.setenv("LITELLM_BASE_URL", "http://localhost:4000")
    client = LiteLLMClient()
    assert client.base_url == "http://localhost:4000/v1"


class _StubClient:
    """Mimics adalflow OpenAIClient streaming yielding both event shapes."""

    def convert_inputs_to_api_kwargs(self, input=None, model_kwargs=None, model_type=None):
        return {}

    async def acall(self, api_kwargs=None, model_type=None):
        async def gen():
            # legacy Chat Completions chunk
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="hello "))]
            )
            # Responses API text-delta event
            yield SimpleNamespace(type="response.output_text.delta", delta="world")
            # reasoning deltas also carry a string .delta but are not answer text
            yield SimpleNamespace(
                type="response.reasoning_text.delta", delta="secret thoughts"
            )
            yield SimpleNamespace(
                type="response.reasoning_summary_text.delta", delta="summary"
            )
            # non-text Responses event (no .choices, no .delta)
            yield SimpleNamespace(type="response.created")

        return gen()


def test_openai_compat_stream_handles_both_event_shapes(monkeypatch):
    """#657: respond_stream must parse Chat Completions chunks and
    Responses API delta events."""
    from api.chat._stream import OpenAIChatStreamer

    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    streamer = OpenAIChatStreamer(
        model="gpt-4o", model_config={"temperature": 1.0, "top_p": 0.8}
    )
    streamer.client = _StubClient()

    async def run():
        return [c async for c in streamer.respond_stream("hi")]

    assert asyncio.run(run()) == ["hello ", "world"]
