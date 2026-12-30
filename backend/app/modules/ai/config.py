# ruff: noqa: E501
"""Settings of the AI modules, and the table of models with their prices.

The key itself, the default budget and the engine's path are core settings (`app.config`).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.config import settings


class AISettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    # Research answers, tool use and writing.
    ai_model_research: str = "claude-opus-5-6"
    # Turns the router judges simple (a definition, a short rewording). Set it to the research model to turn routing off.
    ai_model_standard: str = "claude-sonnet-5-6"
    # Reads the request and picks skills. Never writes an answer.
    ai_model_router: str = "claude-haiku-5-5"
    ai_effort_research: str = "medium"
    ai_effort_standard: str = "medium"
    ai_effort_router: str = "low"
    ai_max_output_tokens: int = 32000
    ai_request_timeout_seconds: float = 600
    ai_max_tool_rounds: int = 16

    ai_monthly_budget_usd: Decimal = Decimal(str(settings.ai_monthly_budget_usd))
    ai_alert_thresholds: str = "50,80,100"
    ai_calls_per_minute: int = 60
    ai_concurrent_turns: int = 3
    ai_reservation_ttl_seconds: int = 1800

    engine_tool_timeout_seconds: float = 180
    chat_history_chars: int = 400_000
    chat_attachment_chars: int = 80_000
    chat_artifact_max_mb: int = 20
    # Labelled stand-in answers while no key is saved. Never in staging or production.
    ai_demo_mode: bool = False

    @model_validator(mode="after")
    def _no_demo_in_production(self) -> AISettings:
        if self.ai_demo_mode and settings.is_production:
            raise ValueError("AI_DEMO_MODE must be off in staging and production")
        return self

    @property
    def thresholds(self) -> list[int]:
        return sorted(int(t) for t in self.ai_alert_thresholds.split(",") if t.strip())


@lru_cache
def ai_settings() -> AISettings:
    return AISettings()


@dataclass(frozen=True)
class ModelInfo:
    """USD per million tokens, first-party Claude API rates as of December 2026."""

    id: str
    name: str
    input: Decimal
    output: Decimal
    cache_read: Decimal
    fallbacks: bool = True  # accepts server-side fallbacks after a safety refusal
    # A second rate card for prompts longer than `long_from` tokens.
    long_from: int | None = None
    long_input: Decimal | None = None
    long_output: Decimal | None = None

    def rates(self, prompt_tokens: int) -> tuple[Decimal, Decimal, Decimal]:
        if self.long_from is not None and prompt_tokens > self.long_from:
            return self.long_input, self.long_output, self.long_input / 10
        return self.input, self.output, self.cache_read


_D = Decimal
MODELS: dict[str, ModelInfo] = {
    m.id: m
    for m in (
        ModelInfo("claude-fable-5-2", "Claude Fable 5.2", _D("8"), _D("40"), _D("0.20")),
        ModelInfo("claude-opus-5-6", "Claude Opus 5.6", _D("4"), _D("20"), _D("0.20")),
        ModelInfo("claude-opus-5-5", "Claude Opus 5.5", _D("4"), _D("20"), _D("0.20")),
        ModelInfo("claude-opus-5", "Claude Opus 5", _D("5"), _D("25"), _D("0.50")),
        ModelInfo("claude-opus-4-8", "Claude Opus 4.8", _D("5"), _D("25"), _D("0.50")),
        ModelInfo("claude-sonnet-5-6", "Claude Sonnet 5.6", _D("2"), _D("10"), _D("0.10")),
        ModelInfo("claude-sonnet-5-5", "Claude Sonnet 5.5", _D("2"), _D("10"), _D("0.10")),
        ModelInfo("claude-sonnet-5", "Claude Sonnet 5", _D("2"), _D("10"), _D("0.20")),
        ModelInfo(
            "claude-haiku-5-5",
            "Claude Haiku 5.5",
            _D("0.10"),
            _D("0.50"),
            _D("0.01"),
            fallbacks=False,
            long_from=100_000,
            long_input=_D("0.50"),
            long_output=_D("2.50"),
        ),
    )
}
# Models this application may be configured to call. The rest are priced because a fallback may answer with them.
SELECTABLE = (
    "claude-fable-5-2",
    "claude-opus-5-6",
    "claude-opus-5-5",
    "claude-sonnet-5-6",
    "claude-sonnet-5-5",
    "claude-haiku-5-5",
)


def model_info(model: str) -> ModelInfo:
    """Prices of a model. An unlisted one is charged at the highest rates, so spending is never understated."""
    return MODELS.get(model) or ModelInfo(model, model, _D("10"), _D("50"), _D("1"))


@lru_cache
def engine_root() -> Path:
    """Folder of the research engine, from ENGINE_PATH."""
    place = Path(settings.engine_path)
    if (place / "skills").is_dir() and (place / "disciplines").is_dir():
        return place.resolve()
    raise RuntimeError(
        f"The research engine was not found in '{place}'. Set ENGINE_PATH to the folder that holds skills/ and disciplines/."
    )
