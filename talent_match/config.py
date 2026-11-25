"""Runtime settings, read from environment variables (and a .env file).

Nothing is read or validated at import time; call ``get_settings()``.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

OPENAI_BASE_URL = "https://api.openai.com/v1"
HF_ROUTER_URL = "https://router.huggingface.co/v1"  # Hugging Face's OpenAI-compatible router


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Model provider -----------------------------------------------------
    llm_provider: Literal["openai", "hf"] = "openai"
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-5.4-mini"
    hf_token: SecretStr | None = None
    hf_model: str = "meta-llama/Llama-3.1-8B-Instruct"
    temperature: float = 0.0
    # Reasoning effort for the screening model ("none", "low", ...). Empty sends
    # nothing. gpt-6-luna needs "none" to accept temperature 0.
    reasoning_effort: str = ""

    # --- Web app --------------------------------------------------------------
    # Comma-separated codes that unlock live screening. Empty disables it.
    access_codes: str = ""
    max_resumes: int = Field(25, ge=1)
    max_file_mb: float = Field(5, gt=0)
    max_resume_chars: int = Field(40_000, ge=1_000)
    max_job_chars: int = Field(30_000, ge=1_000)
    workers_per_screening: int = Field(4, ge=1, le=16)
    max_concurrent_screenings: int = Field(2, ge=1)
    screenings_per_ip_per_hour: int = Field(5, ge=1)
    screenings_per_day: int = Field(40, ge=1)
    access_attempts_per_ip: int = Field(10, ge=1)  # per 15 minutes
    result_ttl_minutes: int = Field(60, ge=5)

    # Folder for the recruiter-code database. Empty keeps codes in memory only.
    data_dir: str = ""

    # --- Build Resume -----------------------------------------------------------
    # Writes the tailored resume; requirements and scoring use openai_model.
    builder_model: str = "gpt-5.4-mini"
    builder_temperature: float = 0.2
    max_build_documents: int = Field(5, ge=0)
    max_build_chars: int = Field(100_000, ge=5_000)  # all candidate text combined
    max_notes_chars: int = Field(4_000, ge=0)
    fetch_timeout_seconds: float = Field(10, gt=0)

    @property
    def model_name(self) -> str:
        return self.hf_model if self.llm_provider == "hf" else self.openai_model

    @property
    def builder_model_name(self) -> str:
        return self.hf_model if self.llm_provider == "hf" else self.builder_model

    @property
    def access_code_list(self) -> list[str]:
        return [c.strip() for c in self.access_codes.split(",") if c.strip()]

    def api_credentials(self) -> tuple[str, str]:
        """Return (api_key, base_url) for the selected provider."""
        if self.llm_provider == "hf":
            if not self.hf_token:
                raise ValueError("Missing HF_TOKEN (LLM_PROVIDER=hf)")
            return self.hf_token.get_secret_value(), HF_ROUTER_URL
        if not self.openai_api_key:
            raise ValueError("Missing OPENAI_API_KEY")
        return self.openai_api_key.get_secret_value(), OPENAI_BASE_URL


@lru_cache
def get_settings() -> Settings:
    return Settings()


def build_llm(
    settings: Settings,
    model: str | None = None,
    temperature: float | None = None,
    reasoning_effort: str | None = None,
):
    """Create the chat model for the configured provider.

    REASONING_EFFORT applies to the screening model only; other models (such as
    the Build Resume writer) get it only when it's passed in.
    """
    from langchain_openai import ChatOpenAI

    api_key, base_url = settings.api_credentials()
    model = model or settings.model_name
    if reasoning_effort is None and model == settings.model_name and settings.llm_provider == "openai":
        reasoning_effort = settings.reasoning_effort
    extra = {"reasoning_effort": reasoning_effort} if reasoning_effort else {}
    return ChatOpenAI(
        model=model,
        temperature=settings.temperature if temperature is None else temperature,
        **extra,
        api_key=api_key,
        base_url=base_url,
        timeout=90,
        max_retries=2,  # transient API errors are retried by the OpenAI client
    )
