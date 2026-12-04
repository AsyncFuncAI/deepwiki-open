"""TDD tests for LiteLLMClient AdalFlow-signature compatibility.

AdalFlow 1.1.x removed ``chat_completion_parser`` from
``OpenAIClient.__init__`` (replaced by deprecated-but-ignored
``non_streaming_chat_completion_parser``; parsing is internal now), and
``env_base_url_name`` was never an OpenAIClient parameter at all.
LiteLLMClient forwarded both blindly, so constructing it raised
``TypeError`` — see DeepWiki issue #635.

Unit tests pin the dispatch helper against both parent signatures; the
integration test constructs the real client against the actually
installed adalflow version (that one failed with ``TypeError:
... env_base_url_name`` before the fix).
"""

from types import SimpleNamespace

import pytest

from api.clients.litellm import forward_supported_kwargs


class OldStyleOpenAIClient:
    """AdalFlow <= 1.0.x: accepts chat_completion_parser, never env_base_url_name."""

    def __init__(
        self,
        api_key=None,
        chat_completion_parser=None,
        input_type="text",
        base_url="https://api.openai.com/v1/",
        env_api_key_name="OPENAI_API_KEY",
    ):
        pass


class NewStyleOpenAIClient:
    """AdalFlow >= 1.1.x: chat_completion_parser gone entirely."""

    def __init__(
        self,
        api_key=None,
        non_streaming_chat_completion_parser=None,
        streaming_chat_completion_parser=None,
        input_type="text",
        base_url="https://api.openai.com/v1/",
        env_api_key_name="OPENAI_API_KEY",
    ):
        pass


ALL_KWARGS = {
    "api_key": "sk-test",
    "chat_completion_parser": lambda c: c,
    "input_type": "text",
    "base_url": "http://litellm:4000/v1",
    "env_api_key_name": "LITELLM_API_KEY",
}


@pytest.mark.parametrize(
    "target", [OldStyleOpenAIClient, NewStyleOpenAIClient],
    ids=["adalflow<=1.0", "adalflow>=1.1"],
)
def test_forwarding_never_includes_unsupported_kwargs(target):
    forwarded, dropped = forward_supported_kwargs(target, dict(ALL_KWARGS))
    unsupported = set(ALL_KWARGS) - set(
        __import__("inspect").signature(target).parameters
    )
    assert unsupported.isdisjoint(set(forwarded))


def test_forwards_parser_on_old_signature():
    parser = lambda c: c.choices[0].message.content  # noqa: E731
    forwarded, _ = forward_supported_kwargs(
        OldStyleOpenAIClient,
        {**ALL_KWARGS, "chat_completion_parser": parser},
    )
    assert forwarded["chat_completion_parser"] is parser


def test_drops_parser_on_new_signature_with_warning(caplog):
    with caplog.at_level("WARNING"):
        forwarded, dropped = forward_supported_kwargs(
            NewStyleOpenAIClient, dict(ALL_KWARGS)
        )
    assert "chat_completion_parser" in dropped
    assert any("chat_completion_parser" in r.message for r in caplog.records)


def test_never_passes_env_base_url_name():
    _, dropped = forward_supported_kwargs(
        OldStyleOpenAIClient,
        {**ALL_KWARGS, "env_base_url_name": "LITELLM_BASE_URL"},
    )
    assert "env_base_url_name" in dropped


def test_no_warning_for_unsupported_default_args(caplog):
    """Dropping an explicit None should not spam warnings."""
    import logging

    with caplog.at_level(logging.WARNING):
        forward_supported_kwargs(
            NewStyleOpenAIClient,
            {**ALL_KWARGS, "chat_completion_parser": None},
        )
    assert not [
        r for r in caplog.records if "chat_completion_parser" in r.message
    ]


# --- Integration against the real installed adalflow ----------------------


def test_real_installed_adalflow_constructs():
    """Against the installed adalflow version, construction works."""
    from api.clients.litellm import LiteLLMClient

    client = LiteLLMClient(api_key="sk-test")
    assert client.base_url == "http://localhost:4000/v1"


def test_real_installed_adalflow_respects_env_base_url(monkeypatch):
    """The env_base_url_name parameter resolves the URL even though the
    parent never sees that kwarg."""
    from api.clients.litellm import LiteLLMClient

    monkeypatch.setenv("LITELLM_BASE_URL", "http://litellm.example:4000")
    client = LiteLLMClient(api_key="sk-test")
    assert client.base_url == "http://litellm.example:4000/v1"
