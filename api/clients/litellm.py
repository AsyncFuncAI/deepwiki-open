import inspect
import os
from typing import Callable, Optional

from adalflow.components.model_client.openai_client import OpenAIClient
from openai import AsyncOpenAI, OpenAI

from api.logger import get_logger

logger = get_logger(__name__)

# Migration notes for params adalflow renamed/removed across versions
# (upstream DeepWiki issue #635).
_REMOVED_PARAM_NOTES = {
    "chat_completion_parser": (
        "removed from OpenAIClient.__init__ in adalflow 1.1.x; "
        "its internal Response-API parsing is used instead"
    ),
}


def forward_supported_kwargs(target, kwargs):
    """Filter kwargs down to what the target callable/class accepts.

    Prevents TypeError on adalflow upgrades; dropped non-default kwargs
    are logged instead of being silently lost.
    """
    supported = set(inspect.signature(target).parameters)
    forwarded = {}
    for key, value in kwargs.items():
        if key in supported:
            forwarded[key] = value
        elif value is not None:
            note = _REMOVED_PARAM_NOTES.get(key, "not in target signature")
            logger.warning(
                "LiteLLMClient: parent does not accept %r (%s).", key, note
            )
    return forwarded, list(kwargs.keys() - forwarded.keys())


class LiteLLMClient(OpenAIClient):
    """
    LiteLLM OpenAI-compatible client.

    LiteLLM exposes an OpenAI-compatible API surface, so we can
    reuse almost all OpenAIClient behavior while overriding only
    the client initialization.

    Expected environment variables:

    LITELLM_BASE_URL=http://litellm:4000
    LITELLM_API_KEY=sk-1234

    Example model names:
        openai/gpt-4o
        anthropic/claude-3-5-sonnet
        gemini/gemini-2.5-pro
        ollama/llama3
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        chat_completion_parser: Optional[Callable] = None,
        input_type: str = "text",
        base_url: Optional[str] = None,
        env_base_url_name: str = "LITELLM_BASE_URL",
        env_api_key_name: str = "LITELLM_API_KEY",
    ):
        resolved_base_url = base_url or os.getenv(
            env_base_url_name, "http://localhost:4000"
        )
        if not resolved_base_url.endswith("/v1"):
            resolved_base_url = f"{resolved_base_url.rstrip('/')}/v1"
        forwarded, _ = forward_supported_kwargs(
            OpenAIClient,
            {
                "api_key": api_key,
                "chat_completion_parser": chat_completion_parser,
                "input_type": input_type,
                "base_url": resolved_base_url,
                "env_api_key_name": env_api_key_name,
            },
        )
        super().__init__(**forwarded)

    def init_sync_client(self):
        """
        Initialize synchronous LiteLLM OpenAI-compatible client.
        """
        api_key = self._api_key or os.getenv(self._env_api_key_name, "dummy")
        return OpenAI(
            api_key=api_key,
            base_url=self.base_url,
        )

    def init_async_client(self):
        """
        Initialize asynchronous LiteLLM OpenAI-compatible client.
        """
        api_key = self._api_key or os.getenv(self._env_api_key_name, "dummy")
        return AsyncOpenAI(
            api_key=api_key,
            base_url=self.base_url,
        )
