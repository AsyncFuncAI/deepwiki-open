import inspect
import logging
import os
from typing import Callable, Optional

from adalflow.components.model_client.openai_client import OpenAIClient
from openai import AsyncOpenAI, OpenAI

logger = logging.getLogger(__name__)

# Parameters removed/renamed by AdalFlow 1.1.x with a migration note.
_REMOVED_PARAM_NOTES = {
    "chat_completion_parser": (
        "removed from OpenAIClient.__init__ in adalflow 1.1.x "
        "(replaced by internal Response-API parsing); dropping it"
    ),
}


def forward_supported_kwargs(target, kwargs):
    """Return (forwarded, dropped): kwargs filtered to what ``target`` accepts.

    ``target`` may be a class (inspected via its __init__/__new__) or any
    callable. AdalFlow changed OpenAIClient's constructor signature
    between versions (1.0.x accepted chat_completion_parser but not
    env_base_url_name; 1.1.x removed chat_completion_parser entirely —
    see upstream DeepWiki issue #635), so forwarding blindly breaks on
    every upgrade. Filtering here keeps construction working across
    versions; kwargs that would be silently lost are logged.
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

        # Forward only the kwargs this installed parent actually accepts,
        # so upgrading adalflow no longer breaks LiteLLMClient
        # construction (see forward_supported_kwargs).
        super().__init__(
            **forward_supported_kwargs(
                OpenAIClient,
                {
                    "api_key": api_key,
                    "chat_completion_parser": chat_completion_parser,
                    "input_type": input_type,
                    "base_url": resolved_base_url,
                    "env_api_key_name": env_api_key_name,
                },
            )[0]
        )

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
