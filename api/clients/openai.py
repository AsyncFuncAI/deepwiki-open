import os
from collections.abc import Callable
from typing import Any, Literal

from adalflow.components.model_client.openai_client import (
    OpenAIClient as _AdalFlowOpenAIClient,
)

DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1/"


def clean_configured_url(value: str | None) -> str | None:
    """Return a usable URL string, ignoring blanks and unexpanded ${VAR} placeholders."""
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    if not stripped or (stripped.startswith("${") and stripped.endswith("}")):
        return None
    return stripped


class OpenAIClient(_AdalFlowOpenAIClient):
    """OpenAI client wrapper supporting custom base_url and OPENAI_BASE_URL."""

    def __init__(
        self,
        api_key: str | None = None,
        non_streaming_chat_completion_parser: Callable[[Any], Any] | None = None,
        streaming_chat_completion_parser: Callable[[Any], Any] | None = None,
        non_streaming_response_parser: Callable[[Any], Any] | None = None,
        streaming_response_parser: Callable[[Any], Any] | None = None,
        input_type: Literal["text", "messages"] = "text",
        base_url: str | None = None,
        env_base_url_name: str = "OPENAI_BASE_URL",
        env_api_key_name: str = "OPENAI_API_KEY",
        organization: str | None = None,
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ):
        self._env_base_url_name = env_base_url_name
        cleaned_api_key = (
            None
            if isinstance(api_key, str)
            and api_key.strip().startswith("${")
            and api_key.strip().endswith("}")
            else api_key
        )
        resolved_base_url = (
            clean_configured_url(base_url)
            or clean_configured_url(os.getenv(env_base_url_name))
            or DEFAULT_OPENAI_BASE_URL
        )
        super().__init__(
            api_key=cleaned_api_key,
            non_streaming_chat_completion_parser=non_streaming_chat_completion_parser,
            streaming_chat_completion_parser=streaming_chat_completion_parser,
            non_streaming_response_parser=non_streaming_response_parser,
            streaming_response_parser=streaming_response_parser,
            input_type=input_type,
            base_url=resolved_base_url,
            env_api_key_name=env_api_key_name,
            organization=organization,
            headers=headers,
            **kwargs,
        )
