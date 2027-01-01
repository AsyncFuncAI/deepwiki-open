import json

import httpx
import pytest

from api.chat import ChatStreamer
from api.config import get_model_config
from api.routers.system import get_model_config as list_providers


@pytest.mark.asyncio
async def test_xindu_is_listed_without_exposing_or_borrowing_a_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-openai")
    monkeypatch.setenv("LITELLM_API_KEY", "unrelated-litellm")
    monkeypatch.setenv("XINDU_API_KEY", "  ")
    catalog = await list_providers()
    assert catalog.defaultProvider == "google"
    provider = next(p for p in catalog.providers if p.id == "xindu")
    assert provider.name == "Xindu"
    assert provider.models[0].id == "gpt-6.3-astra"
    with pytest.raises(ValueError, match="XINDU_API_KEY"):
        ChatStreamer.create(
            provider="xindu", model_config=get_model_config("xindu")["model_kwargs"]
        )


@pytest.mark.parametrize(
    ("model", "endpoint"),
    [
        ("gpt-6.3-astra", "responses"),
        ("claude-opus-5-6", "chat/completions"),
        ("gemini-4-argon", "chat/completions"),
    ],
)
@pytest.mark.asyncio
async def test_xindu_uses_its_own_key_and_model_protocol(monkeypatch, model, endpoint):
    monkeypatch.setenv("XINDU_API_KEY", " gateway-test ")
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://unrelated.invalid/v1")
    requests = []

    async def handle_request(self, request):
        requests.append(request)
        if endpoint == "responses":
            chunk = {"type": "response.output_text.delta", "delta": "answer"}
        else:
            chunk = {"choices": [{"index": 0, "delta": {"content": "answer"}}]}
        return httpx.Response(
            200,
            headers={"Content-Type": "text/event-stream"},
            content=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n",
        )

    monkeypatch.setattr(
        httpx.AsyncHTTPTransport, "handle_async_request", handle_request
    )
    config = get_model_config("xindu", model)
    streamer = ChatStreamer.create(
        provider="xindu", model_config=config["model_kwargs"]
    )
    assert requests == []
    assert [text async for text in streamer.respond_stream("question")] == ["answer"]
    (request,) = requests
    assert request.method == "POST"
    assert str(request.url) == f"https://xindu.xyz/v1/{endpoint}"
    assert request.headers["Authorization"] == "Bearer gateway-test"
    body = json.loads(request.content)
    assert body["model"] == model
    assert body["stream"] is True
    if endpoint == "responses":
        assert body["input"] == "question"
    else:
        assert body["messages"] == [{"role": "user", "content": "question"}]
