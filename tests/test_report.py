# ABOUTME: Unit tests for report generation and formatting.
# ABOUTME: Tests markdown output formatting and score categorization.

import pytest

from citedom.analyzer import ContentAnalysis
from citedom.metrics import GEO16Score
from citedom.report import ReportGenerator, GEOReport


class TestReportFormatting:
    def test_score_category_good(self):
        assert ReportGenerator.score_category(0.8) == "good"

    def test_score_category_ok(self):
        assert ReportGenerator.score_category(0.5) == "ok"

    def test_score_category_bad(self):
        assert ReportGenerator.score_category(0.2) == "bad"

    def test_score_category_boundary_good(self):
        assert ReportGenerator.score_category(0.7) == "good"

    def test_score_category_boundary_ok(self):
        assert ReportGenerator.score_category(0.4) == "ok"

    def test_markdown_contains_url(self):
        report = GEOReport(
            url="https://steel.dev",
            domain="steel.dev",
            generated_at="2026-03-17T00:00:00",
            executive_summary="Test summary",
            ai_visibility_score=75.0,
            geo16_score=0.72,
            geo16_pillar_count=12,
            geo16_details={"metadata_freshness": 1.0, "semantic_html": 1.0},
            content_strategy_scores={"citing_sources": 0.7, "fluency": 0.8},
            strengths=["Good metadata"],
            weaknesses=["Missing structured data"],
            recommendations=[{
                "priority": "high",
                "category": "structured_data",
                "title": "Add Schema.org markup",
                "description": "Implement JSON-LD structured data",
                "expected_impact": "Significant citation improvement",
                "research_basis": "GEO-16 paper (arXiv:2509.10762)"
            }],
            competitor_insights=[],
            pages_analyzed=1,
        )
        md = ReportGenerator.to_markdown(report)
        assert "steel.dev" in md
        assert "75" in md
        assert "Schema.org" in md

    def test_markdown_contains_methodology(self):
        report = GEOReport(
            url="https://example.com",
            domain="example.com",
            generated_at="2026-03-17T00:00:00",
            executive_summary="Test",
            ai_visibility_score=50.0,
            geo16_score=0.5,
            geo16_pillar_count=8,
            pages_analyzed=1,
        )
        md = ReportGenerator.to_markdown(report)
        assert "Methodology" in md
        assert "arXiv:2311.09735" in md

    def test_recommendations_grouped_by_priority(self):
        report = GEOReport(
            url="https://example.com",
            domain="example.com",
            generated_at="2026-03-17T00:00:00",
            executive_summary="Test",
            ai_visibility_score=50.0,
            geo16_score=0.5,
            geo16_pillar_count=8,
            recommendations=[
                {"priority": "high", "title": "Fix A", "category": "X",
                 "description": "Do A", "expected_impact": "big", "research_basis": "paper1"},
                {"priority": "low", "title": "Fix B", "category": "Y",
                 "description": "Do B", "expected_impact": "small", "research_basis": "paper2"},
            ],
            pages_analyzed=1,
        )
        md = ReportGenerator.to_markdown(report)
        assert "HIGH Priority" in md
        assert "LOW Priority" in md

    def test_aggregate_geo16_omits_unset_uniqueness(self):
        analyses = [
            ContentAnalysis(
                url="https://example.com",
                domain="example.com",
                geo16=GEO16Score(
                    metadata_freshness=True,
                    semantic_html=True,
                    structured_data=True,
                    content_depth=0.8,
                    citation_density=0.7,
                    statistical_evidence=0.6,
                    expertise_signals=0.5,
                    readability=0.6,
                    topical_authority=0.5,
                    content_freshness=0.4,
                    multimedia_integration=0.3,
                    internal_linking=0.2,
                    mobile_friendliness=0.9,
                    page_speed_signals=0.8,
                    trustworthiness=0.7,
                    uniqueness=None,
                ),
                strengths=["A", "B"],
                weaknesses=["C"],
                opportunities=["D"],
                ai_visibility_score=50.0,
            )
        ]
        aggregated = ReportGenerator._aggregate_geo16(analyses)
        assert "uniqueness" not in aggregated
        recommendations = ReportGenerator._build_recommendations(aggregated)
        assert all(rec["category"] != "Content Differentiation" for rec in recommendations)

    @pytest.mark.asyncio
    async def test_generate_uses_weighted_overall_score(self):
        analyses = [
            ContentAnalysis(
                url="https://example.com",
                domain="example.com",
                geo16=GEO16Score(
                    metadata_freshness=True,
                    semantic_html=True,
                    structured_data=False,
                    content_depth=0.8,
                    citation_density=0.7,
                    statistical_evidence=0.6,
                    expertise_signals=0.5,
                    readability=0.4,
                    topical_authority=0.3,
                    content_freshness=0.2,
                    multimedia_integration=0.1,
                    internal_linking=0.2,
                    mobile_friendliness=0.9,
                    page_speed_signals=0.8,
                    trustworthiness=0.7,
                    uniqueness=None,
                ),
                strengths=["First", "Second"],
                weaknesses=["Third"],
                opportunities=["Fourth"],
                ai_visibility_score=61.2,
            )
        ]
        report = await ReportGenerator().generate(analyses)
        assert report.geo16_score == round(analyses[0].geo16.overall_score, 3)

    @pytest.mark.asyncio
    async def test_generate_dedupes_strengths_stably(self):
        base_geo = GEO16Score(
            metadata_freshness=True,
            semantic_html=True,
            structured_data=False,
            content_depth=0.8,
            citation_density=0.7,
            statistical_evidence=0.6,
            expertise_signals=0.5,
            readability=0.4,
            topical_authority=0.3,
            content_freshness=0.2,
            multimedia_integration=0.1,
            internal_linking=0.2,
            mobile_friendliness=0.9,
            page_speed_signals=0.8,
            trustworthiness=0.7,
            uniqueness=None,
        )
        analyses = [
            ContentAnalysis(
                url="https://example.com",
                domain="example.com",
                geo16=base_geo,
                strengths=["A", "B"],
                weaknesses=["X"],
                opportunities=[],
                ai_visibility_score=61.2,
            ),
            ContentAnalysis(
                url="https://example.com/about",
                domain="example.com",
                geo16=base_geo,
                strengths=["B", "C"],
                weaknesses=["X", "Y"],
                opportunities=[],
                ai_visibility_score=60.0,
            ),
        ]
        report = await ReportGenerator().generate(analyses)
        assert report.strengths == ["A", "B", "C"]
        assert report.weaknesses == ["X", "Y"]
