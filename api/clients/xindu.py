import os

from adalflow.components.model_client.openai_client import OpenAIClient
from adalflow.core.types import ModelType
from openai import AsyncOpenAI


class XinduClient(OpenAIClient):
    """Text generation through the selected Xindu model's API."""

    async_client: AsyncOpenAI | None

    def __init__(self):
        key = os.getenv("XINDU_API_KEY", "").strip()
        if not key:
            raise ValueError("Set XINDU_API_KEY to use Xindu.")
        super().__init__(
            api_key=key,
            env_api_key_name="XINDU_API_KEY",
            base_url="https://xindu.xyz/v1",
        )

    async def acall(self, api_kwargs: dict, model_type: ModelType = ModelType.LLM):
        # AdalFlow 1.1 uses Responses. The other models need Chat Completions.
        if api_kwargs["model"] == "gpt-6.3-astra" or "messages" in api_kwargs:
            return await super().acall(api_kwargs=api_kwargs, model_type=model_type)

        if self.async_client is None:
            self.async_client = self.init_async_client()
        params = api_kwargs.copy()
        params["messages"] = [{"role": "user", "content": params.pop("input")}]
        return await self.async_client.chat.completions.create(**params)
