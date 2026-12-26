"""SAP AI Core (Generative AI Hub): deployed LLMs accessed via the SAP AI Core SDK."""

from __future__ import annotations

import importlib
import os
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from nao_core.config.llm import ProviderConfig

DEFAULT_RESOURCE_GROUP = "default"


def _resolve_setting(explicit: str | None, env_var: str) -> str | None:
    return explicit or os.environ.get(env_var) or None


def resolve_resource_group(config: ProviderConfig) -> str:
    """Resolve the SAP AI Core resource group from config, env, or default."""
    return _resolve_setting(config.resource_group, "AICORE_RESOURCE_GROUP") or DEFAULT_RESOURCE_GROUP


def ai_core_client(config: ProviderConfig) -> Any:
    """Create an AICoreV2Client from inline config, AICORE_* env vars, or ~/.aicore/config.json."""
    from nao_core.deps import require_dependency

    require_dependency("ai_core_sdk", "aicore", "for the SAP AI Core LLM provider")
    module = importlib.import_module("ai_core_sdk.ai_core_v2_client")
    ai_core_v2_client_cls = module.AICoreV2Client

    base_url = _resolve_setting(config.base_url, "AICORE_BASE_URL")
    auth_url = _resolve_setting(config.auth_url, "AICORE_AUTH_URL")
    client_id = _resolve_setting(config.client_id, "AICORE_CLIENT_ID")
    client_secret = _resolve_setting(config.client_secret, "AICORE_CLIENT_SECRET")

    if any((base_url, auth_url, client_id, client_secret)):
        missing = [
            name
            for name, value in (
                ("base_url / AICORE_BASE_URL", base_url),
                ("auth_url / AICORE_AUTH_URL", auth_url),
                ("client_id / AICORE_CLIENT_ID", client_id),
                ("client_secret / AICORE_CLIENT_SECRET", client_secret),
            )
            if not value
        ]
        if missing:
            raise ValueError(f"SAP AI Core requires {', '.join(missing)}")
        assert base_url and auth_url and client_id and client_secret
        return ai_core_v2_client_cls(
            base_url=base_url,
            auth_url=auth_url,
            client_id=client_id,
            client_secret=client_secret,
            resource_group=resolve_resource_group(config),
        )

    return ai_core_v2_client_cls.from_env()


def proxy_client(config: ProviderConfig) -> Any:
    """Create a GenAIHubProxyClient backed by the configured AICoreV2Client."""
    from nao_core.deps import require_dependency

    require_dependency("gen_ai_hub", "aicore", "for the SAP AI Core LLM provider")
    module = importlib.import_module("gen_ai_hub.proxy.gen_ai_hub_proxy")
    proxy_client_cls = module.GenAIHubProxyClient

    return proxy_client_cls(
        ai_core_client=ai_core_client(config),
        resource_group=resolve_resource_group(config),
    )


def list_deployments(config: ProviderConfig) -> list[str]:
    """List model names of running deployments available in SAP AI Core Generative AI Hub."""
    client = proxy_client(config)
    update_deployments = getattr(client, "update_deployments", None)
    if callable(update_deployments):
        update_deployments()
    deployments = client.get_deployments()
    names = {
        str(name)
        for deployment in deployments
        if (name := getattr(deployment, "model_name", None) or getattr(deployment, "id", None))
    }
    return sorted(names)


def generate_completion(config: ProviderConfig, model: str, prompt_text: str) -> str:
    """Generate a single chat completion via the SAP AI Core Generative AI Hub proxy."""
    from nao_core.deps import require_dependency

    require_dependency("gen_ai_hub", "aicore", "for the SAP AI Core LLM provider")
    openai_proxy = importlib.import_module("gen_ai_hub.proxy.native.openai")

    response = openai_proxy.chat.completions.create(
        model_name=model,
        messages=[{"role": "user", "content": prompt_text}],
        proxy_client=proxy_client(config),
    )
    choices = getattr(response, "choices", None) or []
    content = getattr(choices[0].message, "content", None) if choices else None
    if isinstance(content, list):
        content = "".join(str(part.get("text", "") if isinstance(part, dict) else part) for part in content)
    if not content:
        raise RuntimeError("Empty response from model.")
    return str(content).strip()
