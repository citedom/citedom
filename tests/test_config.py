# ABOUTME: Unit tests for the config module (config.yaml + Pydantic models).
# ABOUTME: Validates default loading, singleton behavior, custom overrides, and value correctness.

from pathlib import Path

import pytest

from geo_optimizer.config import Settings, get_config, load_config, reset_config


@pytest.fixture(autouse=True)
def _clean_config():
    """Ensure each test starts with a fresh config singleton."""
    reset_config()
    yield
    reset_config()


class TestLoadDefaultConfig:
    def test_load_returns_settings(self):
        cfg = load_config()
        assert isinstance(cfg, Settings)

    def test_llm_section_populated(self):
        cfg = load_config()
        assert cfg.llm.page_analysis.model == "gpt-5.4-mini"
        assert cfg.llm.executive_summary.model == "gpt-5.4"

    def test_geo16_section_populated(self):
        cfg = load_config()
        assert len(cfg.geo16.pillar_weights) == 16
        assert len(cfg.geo16.authoritative_domains) == 15

    def test_analysis_section_populated(self):
        cfg = load_config()
        assert len(cfg.analysis.geo_strategies) == 8
        assert cfg.analysis.content_truncation_strategy == 4000

    def test_scraping_section_populated(self):
        cfg = load_config()
        assert cfg.scraping.steel_timeout == 120
        assert cfg.scraping.concurrency == 5

    def test_report_section_populated(self):
        cfg = load_config()
        assert cfg.report.score_thresholds.good == 0.7
        assert cfg.report.recommendation_trigger == 0.4


class TestConfigSingleton:
    def test_get_config_returns_same_object(self):
        a = get_config()
        b = get_config()
        assert a is b

    def test_reset_clears_singleton(self):
        a = get_config()
        reset_config()
        b = get_config()
        assert a is not b

    def test_get_config_returns_settings(self):
        cfg = get_config()
        assert isinstance(cfg, Settings)


class TestCustomConfig:
    def test_load_custom_yaml(self, tmp_path: Path):
        custom = tmp_path / "custom.yaml"
        custom.write_text(
            "llm:\n"
            "  page_analysis:\n"
            "    model: custom-model\n"
            "  max_attempts: 5\n"
        )
        cfg = load_config(custom)
        assert cfg.llm.page_analysis.model == "custom-model"
        assert cfg.llm.max_attempts == 5
        # Other sections should use defaults
        assert cfg.scraping.steel_timeout == 120

    def test_empty_yaml_uses_defaults(self, tmp_path: Path):
        custom = tmp_path / "empty.yaml"
        custom.write_text("")
        cfg = load_config(custom)
        assert isinstance(cfg, Settings)
        assert cfg.llm.page_analysis.model == "gpt-5.4-mini"


class TestPillarWeights:
    def test_weights_sum_to_one(self):
        cfg = load_config()
        total = sum(cfg.geo16.pillar_weights.values())
        assert abs(total - 1.0) < 0.001

    def test_all_16_pillars_present(self):
        cfg = load_config()
        expected_pillars = {
            "metadata_freshness", "semantic_html", "structured_data",
            "content_depth", "citation_density", "statistical_evidence",
            "expertise_signals", "readability", "topical_authority",
            "content_freshness", "multimedia_integration", "internal_linking",
            "mobile_friendliness", "page_speed_signals", "trustworthiness",
            "uniqueness",
        }
        assert set(cfg.geo16.pillar_weights.keys()) == expected_pillars


class TestPerUseCaseModelConfig:
    """Verify each use case has its own model and reasoning effort."""

    def test_page_analysis(self):
        cfg = load_config().llm.page_analysis
        assert cfg.model == "gpt-5.4-mini"
        assert cfg.reasoning_effort == "low"
        assert cfg.temperature == 0.1
        assert cfg.max_tokens == 256

    def test_strategy_scoring(self):
        cfg = load_config().llm.strategy_scoring
        assert cfg.model == "gpt-5.4-mini"
        assert cfg.reasoning_effort == "medium"

    def test_swot_analysis(self):
        cfg = load_config().llm.swot_analysis
        assert cfg.model == "gpt-5.4-mini"
        assert cfg.reasoning_effort == "medium"

    def test_query_suggestions(self):
        cfg = load_config().llm.query_suggestions
        assert cfg.model == "gpt-5.4-mini"
        assert cfg.reasoning_effort == "low"

    def test_competitor_analysis(self):
        cfg = load_config().llm.competitor_analysis
        assert cfg.model == "gpt-5.4-mini"
        assert cfg.reasoning_effort == "medium"

    def test_executive_summary(self):
        cfg = load_config().llm.executive_summary
        assert cfg.model == "gpt-5.4"
        assert cfg.reasoning_effort == "high"

    def test_geval(self):
        cfg = load_config().llm.geval
        assert cfg.model == "gpt-5.4-mini"
        assert cfg.reasoning_effort == "none"
        assert cfg.temperature == 0.0
        assert cfg.max_tokens == 16
        assert cfg.score_clamp_min == 1.0
        assert cfg.score_clamp_max == 5.0

    def test_max_attempts(self):
        cfg = load_config().llm
        assert cfg.max_attempts == 3


class TestConfigValuesMatchDefaults:
    """Verify config.yaml values for non-LLM sections."""

    def test_geo16_thresholds(self):
        cfg = load_config()
        assert cfg.geo16.pillar_pass_threshold == 0.5
        assert cfg.geo16.normalization.content_depth_divisor == 0.3
        assert cfg.geo16.normalization.citation_density_divisor == 5.0
        assert cfg.geo16.normalization.statistical_evidence_divisor == 3.0

    def test_geo16_readability_and_freshness(self):
        cfg = load_config()
        assert cfg.geo16.readability_target_grade == 8
        assert cfg.geo16.content_freshness_reference_year == 2026
        assert cfg.geo16.content_freshness_decay == 0.15

    def test_analysis_defaults(self):
        cfg = load_config()
        assert cfg.analysis.content_truncation_strategy == 4000
        assert cfg.analysis.content_truncation_preview == 3000
        assert cfg.analysis.query_limit == 10
        assert cfg.analysis.visibility_weights.geo16 == 60.0
        assert cfg.analysis.visibility_weights.strategy == 40.0

    def test_scraping_defaults(self):
        cfg = load_config()
        assert cfg.scraping.steel_timeout == 120
        assert cfg.scraping.http_timeout == 30
        assert cfg.scraping.default_max_pages == 10000
        assert cfg.scraping.concurrency == 5

    def test_report_defaults(self):
        cfg = load_config()
        assert cfg.report.score_thresholds.good == 0.7
        assert cfg.report.score_thresholds.ok == 0.4
        assert cfg.report.recommendation_trigger == 0.4
        assert cfg.report.visibility_weights.content == 0.6
        assert cfg.report.visibility_weights.geo16 == 0.4

    def test_authoritative_domains(self):
        cfg = load_config()
        domains = cfg.geo16.authoritative_domains
        assert "wikipedia.org" in domains
        assert "arxiv.org" in domains
        assert "scholar.google.com" in domains

    def test_geo_strategies(self):
        cfg = load_config()
        strategies = cfg.analysis.geo_strategies
        assert "citing_sources" in strategies
        assert "statistical_evidence" in strategies
        assert "unique_vocabulary" in strategies


class TestCustomUseCaseOverride:
    """Verify that users can override individual use case settings."""

    def test_override_single_use_case(self, tmp_path: Path):
        custom = tmp_path / "custom.yaml"
        custom.write_text(
            "llm:\n"
            "  executive_summary:\n"
            "    model: gpt-5.4-pro\n"
            "    reasoning_effort: xhigh\n"
        )
        cfg = load_config(custom)
        assert cfg.llm.executive_summary.model == "gpt-5.4-pro"
        assert cfg.llm.executive_summary.reasoning_effort == "xhigh"
        # Other use cases unchanged
        assert cfg.llm.page_analysis.model == "gpt-5.4-mini"

    def test_override_reasoning_effort_only(self, tmp_path: Path):
        custom = tmp_path / "custom.yaml"
        custom.write_text(
            "llm:\n"
            "  strategy_scoring:\n"
            "    reasoning_effort: high\n"
        )
        cfg = load_config(custom)
        assert cfg.llm.strategy_scoring.reasoning_effort == "high"
        # Model keeps default
        assert cfg.llm.strategy_scoring.model == "gpt-5.4-mini"
