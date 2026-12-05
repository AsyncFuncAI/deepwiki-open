import pytest

from api.chat import ChatStreamer
from api.chat._stream import (
    AnthropicChatStreamer,
    AzureChatStreamer,
    BedrockChatStreamer,
    DashScopeChatStreamer,
    GoogleGenerativeChatStreamer,
    LiteLLMChatStreamer,
    OllamaChatStreamer,
    OpenAIChatStreamer,
    OpenRouterChatStreamer,
)


@pytest.mark.parametrize(
    "provider, expected",
    [
        ("ollama", OllamaChatStreamer),
        ("openrouter", OpenRouterChatStreamer),
        ("openai", OpenAIChatStreamer),
        ("azure", AzureChatStreamer),
        ("bedrock", BedrockChatStreamer),
        ("dashscope", DashScopeChatStreamer),
        ("google", GoogleGenerativeChatStreamer),
        ("litellm", LiteLLMChatStreamer),
        ("anthropic", AnthropicChatStreamer),
    ],
)
def test_every_provider_is_registered(provider, expected):
    assert ChatStreamer._registry[provider] is expected


@pytest.mark.parametrize(
    "provider, expected",
    [
        ("ollama", OllamaChatStreamer),
        ("openrouter", OpenRouterChatStreamer),
        ("openai", OpenAIChatStreamer),
        ("azure", AzureChatStreamer),
        ("bedrock", BedrockChatStreamer),
        ("dashscope", DashScopeChatStreamer),
        ("google", GoogleGenerativeChatStreamer),
        ("litellm", LiteLLMChatStreamer),
        ("anthropic", AnthropicChatStreamer),
    ],
)
def test_create_returns_correct_subclass(monkeypatch, provider, expected):
    monkeypatch.setattr(expected, "__init__", lambda self, **kw: None)
    s = ChatStreamer.create(provider=provider, model="m", model_config={"model": "m"})
    assert isinstance(s, expected)


def test_create_unknown_provider_raises():
    with pytest.raises(RuntimeError, match="not registered"):
        ChatStreamer.create(provider="nope", model=None, model_config={})


def test_openai_client_defaults_and_env_base_url(monkeypatch):
    from api.clients import OpenAIClient

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)

    default_client = OpenAIClient()
    assert str(default_client.sync_client.base_url) == "https://api.openai.com/v1/"
    assert (
        str(default_client.init_async_client().base_url) == "https://api.openai.com/v1/"
    )

    monkeypatch.setenv("OPENAI_BASE_URL", "https://proxy.internal.example/v1")
    env_client = OpenAIClient()
    assert env_client.base_url == "https://proxy.internal.example/v1"
    assert str(env_client.sync_client.base_url) == "https://proxy.internal.example/v1/"
    assert (
        str(env_client.init_async_client().base_url)
        == "https://proxy.internal.example/v1/"
    )

    explicit_client = OpenAIClient(base_url="https://override.example/v1")
    assert explicit_client.base_url == "https://override.example/v1"
    assert str(explicit_client.sync_client.base_url) == "https://override.example/v1/"


def test_openai_client_ignores_blank_or_unexpanded_placeholder(monkeypatch):
    from api.clients import OpenAIClient

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "   ")
    blank_env_client = OpenAIClient(base_url="${OPENAI_BASE_URL}")
    assert str(blank_env_client.sync_client.base_url) == "https://api.openai.com/v1/"


def test_openai_chat_streamer_uses_env_and_provider_config_base_url(monkeypatch):
    from api import config

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://env-gateway.example/v1")
    monkeypatch.setitem(
        config.configs,
        "providers",
        {
            "openai": {
                "default_model": "gpt-4o",
                "models": {"gpt-4o": {"temperature": 0.7}},
            }
        },
    )

    env_streamer = ChatStreamer.create(
        provider="openai",
        model="gpt-4o",
        model_config={"temperature": 0.7},
    )
    assert (
        str(env_streamer.client.sync_client.base_url)
        == "https://env-gateway.example/v1/"
    )

    monkeypatch.setitem(
        config.configs,
        "providers",
        {
            "openai": {
                "base_url": "https://config-gateway.example/v1",
                "initialize_kwargs": {"headers": {"X-Custom-Gateway": "true"}},
                "default_model": "gpt-4o",
                "models": {"gpt-4o": {"temperature": 0.7}},
            }
        },
    )
    cfg_streamer = ChatStreamer.create(
        provider="openai",
        model="gpt-4o",
        model_config={"temperature": 0.7},
    )
    assert (
        str(cfg_streamer.client.sync_client.base_url)
        == "https://config-gateway.example/v1/"
    )
    assert cfg_streamer.client.headers == {"X-Custom-Gateway": "true"}

    model_override_streamer = ChatStreamer.create(
        provider="openai",
        model="gpt-4o",
        model_config={
            "temperature": 0.7,
            "base_url": "https://model-gateway.example/v1",
        },
    )
    assert (
        str(model_override_streamer.client.sync_client.base_url)
        == "https://model-gateway.example/v1/"
    )
    assert "base_url" not in model_override_streamer.model_kwargs
