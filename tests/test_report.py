# ABOUTME: Unit tests for report generation and formatting.
# ABOUTME: Tests markdown output formatting and score categorization.

from geo_optimizer.report import ReportGenerator, GEOReport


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
