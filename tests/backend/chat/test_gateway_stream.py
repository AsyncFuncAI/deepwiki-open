from builtins import anext
from types import SimpleNamespace

import pytest

from api.chat._stream import OpenAIChatStreamer
from api.clients import LiteLLMClient


@pytest.mark.parametrize(
    "event",
    [
        SimpleNamespace(type="response.failed"),
        SimpleNamespace(type="response.incomplete"),
        SimpleNamespace(type="error", message="private provider detail"),
        SimpleNamespace(
            error={"message": "private provider detail"},
            choices=[SimpleNamespace(delta=SimpleNamespace(content="stale"))],
        ),
    ],
)
@pytest.mark.asyncio
async def test_failed_stream_is_not_a_successful_partial_answer(monkeypatch, event):
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    streamer = OpenAIChatStreamer(model="gpt-4o", model_config={"temperature": 1})

    async def stream():
        yield SimpleNamespace(type="response.output_text.delta", delta="draft")
        yield event

    async def acall(**kwargs):
        return stream()

    monkeypatch.setattr(streamer.client, "acall", acall)
    answer = streamer.respond_stream("question")
    assert await anext(answer) == "draft"
    with pytest.raises(RuntimeError, match="stream") as exc:
        await anext(answer)
    assert "private provider detail" not in str(exc.value)


@pytest.mark.parametrize("suffix", ["", "/", "/v1", "/v1/", "/v1///"])
def test_litellm_keeps_one_api_version(monkeypatch, suffix):
    monkeypatch.setenv("LITELLM_API_KEY", "test-only")
    client = LiteLLMClient(base_url="http://localhost:4000/gateway" + suffix)
    assert client.base_url == "http://localhost:4000/gateway/v1"
