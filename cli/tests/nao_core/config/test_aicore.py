from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from nao_core.commands.chat import build_llm_env
from nao_core.commands.debug import check_llm_connection
from nao_core.config import NaoConfig
from nao_core.config.llm import LLMConfig, LLMProvider, ModelConfig, ProviderConfig, aicore, parse_provider
from nao_core.deps import get_required_extras


def _aicore_provider(**overrides: Any) -> ProviderConfig:
    fields: dict[str, Any] = {
        "provider": LLMProvider.AICORE,
        "base_url": "https://api.ai.prod.eu-central-1.aws.ml.hana.ondemand.com/v2",
        "auth_url": "https://tenant.authentication.eu10.hana.ondemand.com/oauth/token",
        "client_id": "client-id",
        "client_secret": "client-secret",
        "resource_group": "my-rg",
        "models": [ModelConfig(id="gpt-4o")],
        **overrides,
    }
    return ProviderConfig(**fields)


@pytest.mark.parametrize("spelling", ["aicore", "ai-core", "ai_core", "sap-ai-core", "sap_ai_core"])
def test_aicore_aliases_parse(spelling: str):
    assert parse_provider(spelling) == LLMProvider.AICORE


def test_aicore_requires_no_api_key_or_inline_base_url():
    provider = ProviderConfig(provider=LLMProvider.AICORE)
    assert provider.requires_api_key is False
    assert provider.base_url is None


def test_aicore_requires_extra():
    config = NaoConfig(project_name="p", llm=LLMConfig(providers=[_aicore_provider()]))
    assert get_required_extras(config) == ["aicore"]


def test_aicore_env_export():
    env = build_llm_env(LLMConfig(providers=[_aicore_provider()]))
    assert env == {
        "AICORE_BASE_URL": "https://api.ai.prod.eu-central-1.aws.ml.hana.ondemand.com/v2",
        "AICORE_AUTH_URL": "https://tenant.authentication.eu10.hana.ondemand.com/oauth/token",
        "AICORE_CLIENT_ID": "client-id",
        "AICORE_CLIENT_SECRET": "client-secret",
        "AICORE_RESOURCE_GROUP": "my-rg",
    }


def test_ai_core_client_uses_inline_credentials():
    mock_cls = MagicMock()
    fake_module = SimpleNamespace(AICoreV2Client=mock_cls)
    with (
        patch("nao_core.deps.require_dependency"),
        patch("nao_core.config.llm.aicore.importlib.import_module", return_value=fake_module),
    ):
        aicore.ai_core_client(_aicore_provider())

    mock_cls.assert_called_once_with(
        base_url="https://api.ai.prod.eu-central-1.aws.ml.hana.ondemand.com/v2",
        auth_url="https://tenant.authentication.eu10.hana.ondemand.com/oauth/token",
        client_id="client-id",
        client_secret="client-secret",
        resource_group="my-rg",
    )


def test_ai_core_client_falls_back_to_from_env(monkeypatch):
    for var in (
        "AICORE_BASE_URL",
        "AICORE_AUTH_URL",
        "AICORE_CLIENT_ID",
        "AICORE_CLIENT_SECRET",
        "AICORE_RESOURCE_GROUP",
    ):
        monkeypatch.delenv(var, raising=False)

    mock_cls = MagicMock()
    fake_module = SimpleNamespace(AICoreV2Client=mock_cls)
    with (
        patch("nao_core.deps.require_dependency"),
        patch("nao_core.config.llm.aicore.importlib.import_module", return_value=fake_module),
    ):
        aicore.ai_core_client(ProviderConfig(provider=LLMProvider.AICORE))

    mock_cls.from_env.assert_called_once_with()


def test_ai_core_client_rejects_partial_credentials(monkeypatch):
    for var in ("AICORE_AUTH_URL", "AICORE_CLIENT_ID", "AICORE_CLIENT_SECRET"):
        monkeypatch.delenv(var, raising=False)

    fake_module = SimpleNamespace(AICoreV2Client=MagicMock())
    with (
        patch("nao_core.deps.require_dependency"),
        patch("nao_core.config.llm.aicore.importlib.import_module", return_value=fake_module),
        pytest.raises(ValueError, match="AICORE_AUTH_URL"),
    ):
        aicore.ai_core_client(ProviderConfig(provider=LLMProvider.AICORE, base_url="https://api.ai.example.com/v2"))


def test_debug_lists_aicore_deployments():
    fake_proxy = MagicMock()
    fake_proxy.get_deployments.return_value = [
        SimpleNamespace(model_name="gpt-4o", id="dep-1"),
        SimpleNamespace(model_name="anthropic--claude-3.5-sonnet", id="dep-2"),
    ]
    provider = _aicore_provider(models=[ModelConfig(id="gpt-4o"), ModelConfig(id="missing-model")])
    with patch("nao_core.config.llm.aicore.proxy_client", return_value=fake_proxy):
        ok, message = check_llm_connection(provider)

    assert ok is True
    assert message == (
        "Connected successfully (2 models available). Warning: configured model(s) not in provider list: missing-model"
    )
    fake_proxy.update_deployments.assert_called_once_with()


def test_generate_completion_returns_text():
    fake_proxy = MagicMock()
    fake_openai = SimpleNamespace(chat=MagicMock())
    fake_openai.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="  Hello from AI Core  "))]
    )
    with (
        patch("nao_core.deps.require_dependency"),
        patch("nao_core.config.llm.aicore.proxy_client", return_value=fake_proxy),
        patch("nao_core.config.llm.aicore.importlib.import_module", return_value=fake_openai),
    ):
        result = aicore.generate_completion(_aicore_provider(), "gpt-4o", "Say hi")

    assert result == "Hello from AI Core"
    fake_openai.chat.completions.create.assert_called_once_with(
        model_name="gpt-4o",
        messages=[{"role": "user", "content": "Say hi"}],
        proxy_client=fake_proxy,
    )
