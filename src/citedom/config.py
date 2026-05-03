# ABOUTME: Configuration loader using Pydantic models validated from config.yaml.
# ABOUTME: Provides get_config() singleton and load_config() for custom YAML paths.

from __future__ import annotations

from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel, Field


class ModelTaskConfig(BaseModel):
    """Per-use-case model and reasoning settings."""

    model: str = "gpt-5.4-mini"
    reasoning_effort: str = "medium"


class PageAnalysisConfig(ModelTaskConfig):
    """Page analysis task settings (uses Chat Completions API)."""

    reasoning_effort: str = "low"
    temperature: float = 0.1
    max_tokens: int = 256


class GEvalConfig(ModelTaskConfig):
    """G-Eval numeric scoring task settings."""

    reasoning_effort: str = "none"
    temperature: float = 0.0
    max_tokens: int = 16
    score_clamp_min: float = 1.0
    score_clamp_max: float = 5.0


class ExecutiveSummaryConfig(ModelTaskConfig):
    """Executive summary task settings (uses Responses API with reasoning)."""

    model: str = "gpt-5.4"
    reasoning_effort: str = "high"


class LLMConfig(BaseModel):
    """LLM client settings: shared retry config and per-use-case task configs."""

    max_attempts: int = 3
    page_analysis: PageAnalysisConfig = Field(default_factory=PageAnalysisConfig)
    strategy_scoring: ModelTaskConfig = Field(default_factory=ModelTaskConfig)
    swot_analysis: ModelTaskConfig = Field(default_factory=ModelTaskConfig)
    query_suggestions: ModelTaskConfig = Field(
        default_factory=lambda: ModelTaskConfig(reasoning_effort="low")
    )
    competitor_analysis: ModelTaskConfig = Field(default_factory=ModelTaskConfig)
    executive_summary: ExecutiveSummaryConfig = Field(
        default_factory=ExecutiveSummaryConfig
    )
    geval: GEvalConfig = Field(default_factory=GEvalConfig)


class NormalizationConfig(BaseModel):
    """Normalization divisors for GEO-16 measurement functions."""

    content_depth_divisor: float = 0.3
    citation_density_divisor: float = 5.0
    statistical_evidence_divisor: float = 3.0


class GEO16Config(BaseModel):
    """GEO-16 pillar weights and thresholds.

    Domain classifications are handled by domain_classifier module
    with JSON caching at domain_cache/classifications.json.
    """

    pillar_pass_threshold: float = 0.5
    pillar_weights: dict[str, float] = Field(default_factory=dict)
    normalization: NormalizationConfig = Field(default_factory=NormalizationConfig)
    readability_target_grade: int = 8
    content_freshness_reference_year: int = 2026
    content_freshness_decay: float = 0.15


class VisibilityWeightsAnalysis(BaseModel):
    """Visibility score component weights for the analyzer."""

    geo16: float = 60.0
    strategy: float = 40.0


class AnalysisConfig(BaseModel):
    """Core analysis engine settings."""

    geo_strategies: list[str] = Field(default_factory=list)
    content_truncation_strategy: int = 4000
    content_truncation_preview: int = 3000
    query_limit: int = 10
    visibility_weights: VisibilityWeightsAnalysis = Field(
        default_factory=VisibilityWeightsAnalysis
    )


class ScrapingConfig(BaseModel):
    """Web scraping timeout and concurrency settings."""

    steel_timeout: int = 120
    http_timeout: int = 30
    default_max_pages: int = 10000
    concurrency: int = 5


class ScoreThresholds(BaseModel):
    """Score category thresholds for report generation."""

    good: float = 0.7
    ok: float = 0.4


class VisibilityWeightsReport(BaseModel):
    """Visibility score component weights for the report."""

    content: float = 0.6
    geo16: float = 0.4


class ReportConfig(BaseModel):
    """Report generation settings."""

    score_thresholds: ScoreThresholds = Field(default_factory=ScoreThresholds)
    recommendation_trigger: float = 0.4
    visibility_weights: VisibilityWeightsReport = Field(
        default_factory=VisibilityWeightsReport
    )


class AgentReadinessConfig(BaseModel):
    """Agent readiness evaluation settings."""

    enabled: bool = True
    http_timeout: int = 10
    include_commerce: bool = True
    skip_checks: list[str] = Field(default_factory=list)


class Settings(BaseModel):
    """Root configuration model validated from config.yaml."""

    llm: LLMConfig = Field(default_factory=LLMConfig)
    geo16: GEO16Config = Field(default_factory=GEO16Config)
    analysis: AnalysisConfig = Field(default_factory=AnalysisConfig)
    scraping: ScrapingConfig = Field(default_factory=ScrapingConfig)
    report: ReportConfig = Field(default_factory=ReportConfig)
    agent_readiness: AgentReadinessConfig = Field(default_factory=AgentReadinessConfig)


# Bundled default config inside the package for wheel/Git installs.
_CONFIG_PATH = Path(__file__).with_name("config.yaml")
_cached_config: Optional[Settings] = None


def load_config(path: Path | str | None = None) -> Settings:
    """Load and validate configuration from a YAML file.

    Args:
        path: Path to a YAML config file. Defaults to the bundled config.yaml.

    Returns:
        A validated Settings instance.
    """
    config_path = Path(path) if path else _CONFIG_PATH
    with open(config_path) as f:
        raw = yaml.safe_load(f)
    return Settings(**(raw or {}))


def get_config() -> Settings:
    """Return the cached singleton Settings, loading from bundled config.yaml on first call."""
    global _cached_config
    if _cached_config is None:
        _cached_config = load_config()
    return _cached_config


def reset_config() -> None:
    """Clear the cached singleton so the next get_config() reloads from disk."""
    global _cached_config
    _cached_config = None
