"""Application configuration.

All runtime configuration is loaded once into a typed :class:`Settings` object.
This is the only module that reads the environment; everything else receives
settings through dependency injection or :func:`get_settings`.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["development", "staging", "production"]

# "auto" picks "live" when the provider keys are present and "demo" otherwise.
# "fake" returns fixed strings and exists only for the test suite.
LLMMode = Literal["auto", "live", "demo", "fake"]
ResolvedLLMMode = Literal["live", "demo", "fake"]

SearchMode = Literal["auto", "live", "off", "fake"]
ResolvedSearchMode = Literal["live", "off", "fake"]

EmbedderName = Literal["openai", "local"]
ReasoningEffort = Literal["none", "low", "medium", "high"]

MIN_SECRET_CHARS = 32


DEFAULT_REFUSAL = "I'm sorry, but I can only answer questions related to hospital services."


class ModelPrice(BaseModel):
    """USD price per million tokens, used to estimate cost for observability."""

    input_per_1m: float
    output_per_1m: float


def _default_model_prices() -> dict[str, ModelPrice]:
    return {
        "openai/gpt-oss-20b": ModelPrice(input_per_1m=0.10, output_per_1m=0.50),
        "openai/gpt-oss-120b": ModelPrice(input_per_1m=0.15, output_per_1m=0.75),
        "google/gemini-3.5-flash-lite": ModelPrice(input_per_1m=0.30, output_per_1m=2.50),
    }


class Settings(BaseSettings):
    """Typed application settings loaded from ``SAHANA_*`` environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="SAHANA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        # A failed check must not print the other settings, which include secrets.
        hide_input_in_errors=True,
    )

    # -- Application -------------------------------------------------------
    app_name: str = "Sahana"
    app_env: AppEnv = "development"
    hospital_name: str = "Serendib General Hospital"
    # Appointment times are stored in UTC and shown in the hospital's own zone.
    hospital_timezone: str = "Asia/Colombo"
    log_level: str = "INFO"
    log_json: bool = False
    cors_allow_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # -- Sign-in (see ADR 0017) --------------------------------------------
    # A caller proves control of a phone number with a one-time code. "webhook"
    # posts the code to an SMS gateway; "demo" returns it in the response so the
    # app can be tried without one, and is refused when app_env is production.
    auth_code_delivery: Literal["webhook", "demo"] = "webhook"
    auth_secret: str | None = None
    auth_session_hours: int = Field(default=12, ge=1, le=168)
    auth_cookie_secure: bool = True
    auth_code_ttl_seconds: int = Field(default=300, ge=60, le=900)
    auth_code_max_attempts: int = Field(default=5, ge=1, le=10)
    sms_webhook_url: str | None = None
    sms_webhook_token: str | None = None

    # -- Database ----------------------------------------------------------
    # ``database_url`` is the pooled runtime connection and must use the
    # ``postgresql+asyncpg`` scheme. ``database_migration_url`` is the direct
    # connection for Alembic, since DDL needs a stable session that a
    # transaction-mode pooler does not provide.
    database_url: str | None = None
    database_migration_url: str | None = None
    # A chat turn briefly uses two connections at once (patient lookup and memory
    # recall) and none while a model is answering. See ADR 0014.
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: float = 30.0
    db_echo: bool = False
    seed_demo_data: bool = False

    # -- Vector store and embeddings ---------------------------------------
    qdrant_url: str | None = None
    qdrant_api_key: str | None = None
    qdrant_kb_collection: str = "sahana_kb"
    qdrant_cag_collection: str = "sahana_cag"
    # "auto" uses OpenAI when a key is present and the local model otherwise.
    kb_embedder: Literal["auto", "openai", "local"] = "auto"
    openai_api_key: str | None = None
    openai_embedding_model: str = "text-embedding-3-small"
    local_embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    fastembed_cache_dir: str | None = None
    # MiniLM reads at most 256 tokens, so chunks stay below that for both models.
    kb_chunk_tokens: int = 200
    kb_chunk_overlap: int = 40

    # -- Answer cache ------------------------------------------------------
    # Only answers grounded in the public knowledge base are cached. Records are
    # personal, web results go stale, and small talk depends on the conversation.
    cag_similarity_threshold: float = 0.92
    cag_ttl_seconds: int = 86400
    cag_cacheable_routes: list[str] = Field(default_factory=lambda: ["rag"])
    cache_store_enabled: bool = True

    # -- Language models (see ADR 0009) ------------------------------------
    llm_mode: LLMMode = "auto"
    groq_api_key: str | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    openrouter_api_key: str | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_referer: str = "https://github.com/Pawan-Prabhashana/Health-assistant"
    openrouter_title: str = "Sahana"
    guardrail_model: str = "openai/gpt-oss-20b"
    router_model: str = "openai/gpt-oss-120b"
    synth_model: str = "google/gemini-3.5-flash-lite"
    # A Groq model that stands in for any of the three when it fails, runs out of
    # quota, or has no key. Groq counts usage per model, so this one has its own.
    # It must be able to write Sinhala and Tamil, which the gpt-oss models cannot.
    backup_model: str | None = "qwen/qwen3.8-27b"
    backup_reasoning_effort: ReasoningEffort | None = "none"
    # Sent only to the two classifiers, which need speed rather than depth.
    classifier_reasoning_effort: ReasoningEffort | None = "low"
    llm_timeout_seconds: float = 15.0
    llm_max_retries: int = 2
    llm_structured_repair_attempts: int = 1
    model_prices: dict[str, ModelPrice] = Field(default_factory=_default_model_prices)

    # -- Decision graph (see ADR 0010) -------------------------------------
    # An uncertain route falls back to the knowledge base, which answers only from
    # approved documents and says so when it finds nothing.
    router_min_confidence: float = 0.5
    router_fallback_route: Literal["crm", "rag", "direct", "web_search"] = "rag"
    cag_route_match_policy: Literal["any_allowlisted", "match_router"] = "any_allowlisted"
    refusal_message: str = DEFAULT_REFUSAL

    # -- Retrieval grading and web search (see ADR 0011) -------------------
    rag_top_k: int = 4
    crag_grader_role: Literal["guardrail", "router", "synth"] = "guardrail"
    crag_min_relevant: int = 1
    crag_corrective_fallback: bool = True
    rag_score_gate_openai: float = 0.2
    rag_score_gate_local: float = 0.25
    tavily_mode: SearchMode = "auto"
    tavily_api_key: str | None = None
    tavily_base_url: str = "https://api.tavily.com"
    tavily_max_results: int = 5
    tavily_timeout_seconds: float = 10.0
    tavily_max_retries: int = 2

    # -- Conversation memory (see ADR 0012) --------------------------------
    memory_recall_turns: int = 6
    memory_summary_threshold: int = 12
    summary_model_role: Literal["guardrail", "router", "synth"] = "guardrail"
    sse_keepalive_seconds: float = 15.0

    # -- Abuse controls (see ADR 0015) -------------------------------------
    # Counters live in process memory, so running several api replicas needs a
    # shared store. ``trust_proxy_headers`` must be true only behind a proxy that
    # overwrites X-Real-IP, as the bundled nginx does.
    rate_limit_enabled: bool = True
    rate_limit_chat: str = "30/minute"
    rate_limit_code_per_phone: str = "5/15minute"
    rate_limit_auth_per_ip: str = "100/15minute"
    trust_proxy_headers: bool = False
    max_request_bytes: int = 65536
    max_sessions_per_patient: int = 100

    @field_validator(
        "auth_secret",
        "sms_webhook_url",
        "sms_webhook_token",
        "database_url",
        "database_migration_url",
        "fastembed_cache_dir",
        "qdrant_url",
        "qdrant_api_key",
        "groq_api_key",
        "openrouter_api_key",
        "openai_api_key",
        "tavily_api_key",
        "classifier_reasoning_effort",
        mode="before",
    )
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        """Treat a blank env line such as ``SAHANA_DATABASE_URL=`` as unset."""
        if isinstance(value, str) and value.strip() == "":
            return None
        return value

    @field_validator("hospital_timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown time zone: {value}") from exc
        return value

    @model_validator(mode="after")
    def _refuse_insecure_production(self) -> Self:
        """Stop a production process that could not verify who a caller is."""
        if self.app_env != "production":
            return self
        if self.auth_code_delivery == "demo":
            raise ValueError(
                "SAHANA_AUTH_CODE_DELIVERY=demo shows sign-in codes on screen and cannot be "
                "used when SAHANA_APP_ENV=production"
            )
        if self.auth_secret is None or len(self.auth_secret) < MIN_SECRET_CHARS:
            raise ValueError(
                f"SAHANA_AUTH_SECRET must be at least {MIN_SECRET_CHARS} characters when "
                "SAHANA_APP_ENV=production (generate one with: openssl rand -hex 32)"
            )
        return self

    @property
    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.hospital_timezone)

    @property
    def resolved_llm_mode(self) -> ResolvedLLMMode:
        """The mode actually in use once "auto" is resolved against the keys."""
        if self.llm_mode != "auto":
            return self.llm_mode
        return "live" if self.groq_api_key else "demo"

    @property
    def resolved_tavily_mode(self) -> ResolvedSearchMode:
        if self.tavily_mode != "auto":
            return self.tavily_mode
        return "live" if self.tavily_api_key else "off"

    @property
    def resolved_kb_embedder(self) -> EmbedderName:
        if self.kb_embedder != "auto":
            return self.kb_embedder
        return "openai" if self.openai_api_key else "local"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide :class:`Settings` singleton."""
    return Settings()
