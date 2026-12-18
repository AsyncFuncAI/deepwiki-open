import asyncio
import json
from types import SimpleNamespace

import pytest

from api import config
from api.chat import ChatStreamer


@pytest.mark.parametrize("filename", ["generator.json", "generator.litellm.json"])
@pytest.mark.parametrize("base_url", [None, "https://api.openai.com/v1/"])
def test_bundled_native_openai_uses_luna(monkeypatch, filename, base_url):
    monkeypatch.setattr(config, "CONFIG_DIR", None)
    if base_url is None:
        monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    else:
        monkeypatch.setenv("OPENAI_BASE_URL", base_url)

    providers = config.load_json_config(filename)["providers"]
    openai_provider = providers["openai"]
    assert next(iter(openai_provider["models"])) == "gpt-6-luna"
    assert providers["openrouter"]["default_model"] == "openai/gpt-5-nano"

    openai_provider["model_client"] = config.CLIENT_CLASSES["OpenAIClient"]
    monkeypatch.setitem(config.configs, "providers", providers)
    assert config.get_model_config("openai")["model_kwargs"] == {
        "model": "gpt-6-luna",
    }
    assert config.get_model_config("openai", "gpt-5-nano")["model_kwargs"] == {
        "model": "gpt-5-nano",
        "temperature": 1.0,
    }


def test_openai_gateway_keeps_bundled_default(monkeypatch):
    monkeypatch.setattr(config, "CONFIG_DIR", None)
    monkeypatch.setenv("OPENAI_BASE_URL", "https://gateway.example/v1")
    providers = config.load_generator_config()["providers"]
    assert providers["openai"]["default_model"] == "gpt-5-nano"
    assert "gpt-6-luna" not in providers["openai"]["models"]


def test_custom_openai_default_is_not_rewritten(monkeypatch, tmp_path):
    custom = {"default_model": "gpt-5-nano", "models": {"gpt-5-nano": {}}}
    (tmp_path / "generator.json").write_text(
        json.dumps({"providers": {"openai": custom}}), encoding="utf-8"
    )
    monkeypatch.setattr(config, "CONFIG_DIR", str(tmp_path))
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    assert config.load_json_config("generator.json")["providers"]["openai"] == custom


@pytest.mark.parametrize(
    "model_kwargs",
    [{"model": "gpt-6-luna"}, {"model": "custom", "temperature": 0.6, "top_p": 0.8}],
)
def test_openai_stream_calls_chat_completions(monkeypatch, model_kwargs):
    request = {}

    class Stream:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            pass

        async def __aiter__(self):
            yield SimpleNamespace(choices=[])
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content=None))]
            )
            yield SimpleNamespace(
                choices=[SimpleNamespace(delta=SimpleNamespace(content="hello"))]
            )

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            pass

        def __init__(self):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

        async def create(self, **kwargs):
            request.update(kwargs)
            return Stream()

    monkeypatch.setattr("openai.AsyncOpenAI", Client)
    streamer = ChatStreamer.create(provider="openai", model_config=model_kwargs)

    async def read():
        return [chunk async for chunk in streamer.respond_stream("Explain this code")]

    assert asyncio.run(read()) == ["hello"]
    assert request == {
        "messages": [{"role": "user", "content": "Explain this code"}],
        "stream": True,
        **model_kwargs,
    }
