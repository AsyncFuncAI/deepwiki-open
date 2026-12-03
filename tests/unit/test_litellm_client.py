import ast
import inspect
from pathlib import Path

import pytest

from api.clients.litellm import LiteLLMClient


def test_constructs_with_defaults(monkeypatch):
    monkeypatch.setenv("LITELLM_BASE_URL", "http://litellm.test")
    client = LiteLLMClient()
    assert client.base_url == "http://litellm.test/v1"


def test_appends_v1_when_missing():
    client = LiteLLMClient(base_url="http://proxy.test")
    assert client.base_url == "http://proxy.test/v1"


def test_init_sync_and_async_clients(monkeypatch):
    monkeypatch.delenv("LITELLM_API_KEY", raising=False)
    monkeypatch.setenv("LITELLM_BASE_URL", "http://litellm.test")
    client = LiteLLMClient()
    assert str(client.init_sync_client().base_url).rstrip("/") == "http://litellm.test/v1"
    assert str(client.init_async_client().base_url).rstrip("/") == "http://litellm.test/v1"


_SUPER_KEYWORDS_EXCLUDED = {"kwargs"}


def _super_init_keywords(source_path: Path):
    tree = ast.parse(source_path.read_text())
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        is_super_call = (
            isinstance(func, ast.Name) and func.id == "super"
        ) or (
            isinstance(func, ast.Attribute)
            and isinstance(func.value, ast.Call)
            and isinstance(func.value.func, ast.Name)
            and func.value.func.id == "super"
        )
        if is_super_call:
            return {
                kw.arg
                for kw in node.keywords
                if kw.arg is not None and kw.arg not in _SUPER_KEYWORDS_EXCLUDED
            }
    return set()


def test_super_call_forwards_no_dead_kwargs(tmp_path):
    source_path = Path(inspect.getfile(LiteLLMClient))
    keywords = _super_init_keywords(source_path)
    legacy_kwargs = {"chat_completion_parser", "env_base_url_name"}
    leaked = keywords & legacy_kwargs
    assert not leaked, f"dead kwargs forwarded to super(): {sorted(leaked)}"


@pytest.mark.parametrize(
    "kwarg",
    [
        "api_key",
        "input_type",
        "base_url",
        "env_api_key_name",
        "chat_completion_parser",
        "env_base_url_name",
    ],
)
def test_public_signature_preserves_parameters(kwarg):
    assert kwarg in inspect.signature(LiteLLMClient.__init__).parameters
