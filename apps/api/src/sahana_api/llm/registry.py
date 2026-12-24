"""Role registry and factory.

The registry maps ``guardrail | router | synth`` to a configured ``ChatModel`` so
callers ask for a role, not a vendor. The factory selects real provider clients,
the offline demo model, or the test fake from ``llm_mode``.
"""

from __future__ import annotations

from dataclasses import dataclass

from sahana_api.config import ReasoningEffort, Settings
from sahana_api.llm.base import ChatModel, ProviderNotConfiguredError, Role
from sahana_api.llm.demo import DemoChatModel
from sahana_api.llm.fake import FakeChatModel
from sahana_api.llm.fallback import FallbackChatModel
from sahana_api.llm.provider import ProviderClient

_ROLES: tuple[Role, ...] = ("guardrail", "router", "synth")


@dataclass(frozen=True)
class ModelRegistry:
    """Immutable role → model mapping."""

    models: dict[Role, ChatModel]

    def get_model(self, role: Role) -> ChatModel:
        """Return the model for ``role``.

        :raises ProviderNotConfiguredError: if the role has no configured model.
        """
        try:
            return self.models[role]
        except KeyError as exc:
            raise ProviderNotConfiguredError(f"no model configured for role '{role}'") from exc

    def configured_roles(self) -> frozenset[Role]:
        """Return the set of roles with a configured model."""
        return frozenset(self.models)

    async def aclose(self) -> None:
        """Close any provider clients holding HTTP connections."""
        for model in self.models.values():
            if isinstance(model, ProviderClient | FallbackChatModel):
                await model.aclose()


@dataclass(frozen=True)
class _RoleSpec:
    role: Role
    model: str
    api_key: str | None
    base_url: str
    extra_headers: dict[str, str] | None
    reasoning_effort: ReasoningEffort | None


def _role_specs(settings: Settings) -> list[_RoleSpec]:
    """Build the provider spec for each role from settings."""
    openrouter_headers = {
        "HTTP-Referer": settings.openrouter_referer,
        "X-Title": settings.openrouter_title,
    }
    return [
        _RoleSpec(
            "guardrail",
            settings.guardrail_model,
            settings.groq_api_key,
            settings.groq_base_url,
            None,
            settings.classifier_reasoning_effort,
        ),
        _RoleSpec(
            "router",
            settings.router_model,
            settings.groq_api_key,
            settings.groq_base_url,
            None,
            settings.classifier_reasoning_effort,
        ),
        _RoleSpec(
            "synth",
            settings.synth_model,
            settings.openrouter_api_key,
            settings.openrouter_base_url,
            openrouter_headers,
            None,
        ),
    ]


def build_model_registry(settings: Settings) -> ModelRegistry:
    """Build a :class:`ModelRegistry` for the resolved ``llm_mode``."""
    if settings.resolved_llm_mode == "demo":
        return ModelRegistry({role: DemoChatModel(role) for role in _ROLES})
    if settings.resolved_llm_mode == "fake":
        return ModelRegistry(
            {role: FakeChatModel(role=role, model=f"fake-{role}") for role in _ROLES}
        )

    models: dict[Role, ChatModel] = {}
    for spec in _role_specs(settings):
        backup = _backup(settings, spec.role)
        if spec.api_key is None:
            if backup is not None:
                models[spec.role] = backup
            continue
        # With a stand-in ready, switching at once beats waiting to retry.
        retries = settings.llm_max_retries if backup is None else 0
        primary = _client(settings, spec, retries)
        models[spec.role] = (
            primary if backup is None else FallbackChatModel(spec.role, primary, backup)
        )
    return ModelRegistry(models)


def _client(settings: Settings, spec: _RoleSpec, max_retries: int) -> ProviderClient:
    assert spec.api_key is not None
    return ProviderClient(
        role=spec.role,
        model=spec.model,
        api_key=spec.api_key,
        base_url=spec.base_url,
        prices=settings.model_prices,
        timeout=settings.llm_timeout_seconds,
        max_retries=max_retries,
        repair_attempts=settings.llm_structured_repair_attempts,
        extra_headers=spec.extra_headers,
        reasoning_effort=spec.reasoning_effort,
    )


def _backup(settings: Settings, role: Role) -> ProviderClient | None:
    if settings.backup_model is None or settings.groq_api_key is None:
        return None
    spec = _RoleSpec(
        role,
        settings.backup_model,
        settings.groq_api_key,
        settings.groq_base_url,
        None,
        settings.backup_reasoning_effort,
    )
    return _client(settings, spec, settings.llm_max_retries)
