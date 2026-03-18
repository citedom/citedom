# ABOUTME: Implements the GEO-16 quality pillars from arXiv 2509.10762v1.
# ABOUTME: Evaluates HTML pages against 16 signals that predict generative search engine citations.
from __future__ import annotations

import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup, Tag
from pydantic import BaseModel, Field, model_validator

from geo_optimizer.config import get_config


class GEO16Score(BaseModel):
    """Scores for each of the 16 GEO quality pillars plus computed aggregates."""

    metadata_freshness: bool = False
    semantic_html: bool = False
    structured_data: bool = False
    content_depth: float = Field(default=0.0, ge=0.0, le=1.0)
    citation_density: float = Field(default=0.0, ge=0.0, le=1.0)
    statistical_evidence: float = Field(default=0.0, ge=0.0, le=1.0)
    expertise_signals: float = Field(default=0.0, ge=0.0, le=1.0)
    readability: float = Field(default=0.0, ge=0.0, le=1.0)
    topical_authority: float = Field(default=0.0, ge=0.0, le=1.0)
    content_freshness: float = Field(default=0.0, ge=0.0, le=1.0)
    multimedia_integration: float = Field(default=0.0, ge=0.0, le=1.0)
    internal_linking: float = Field(default=0.0, ge=0.0, le=1.0)
    mobile_friendliness: float = Field(default=0.0, ge=0.0, le=1.0)
    page_speed_signals: float = Field(default=0.0, ge=0.0, le=1.0)
    trustworthiness: float = Field(default=0.0, ge=0.0, le=1.0)
    uniqueness: float = Field(default=0.0, ge=0.0, le=1.0)

    # Computed aggregates
    overall_score: float = Field(default=0.0, ge=0.0, le=1.0)
    pillar_count: int = Field(default=0, ge=0, le=16)

    @model_validator(mode="after")
    def _compute_aggregates(self) -> "GEO16Score":
        """Compute overall_score (weighted average) and pillar_count."""
        cfg = get_config().geo16
        pillar_weights = cfg.pillar_weights
        pillar_pass_threshold = cfg.pillar_pass_threshold

        pillar_values = _pillar_values(self)
        weighted_sum = sum(
            pillar_values[name] * weight for name, weight in pillar_weights.items()
        )
        total_weight = sum(pillar_weights.values())
        self.overall_score = round(min(weighted_sum / total_weight, 1.0), 4)
        self.pillar_count = sum(
            1 for v in pillar_values.values() if v > pillar_pass_threshold
        )
        return self


def _pillar_values(score: GEO16Score) -> dict[str, float]:
    """Return a dict mapping each pillar name to its numeric value (bools become 1.0/0.0)."""
    return {
        "metadata_freshness": 1.0 if score.metadata_freshness else 0.0,
        "semantic_html": 1.0 if score.semantic_html else 0.0,
        "structured_data": 1.0 if score.structured_data else 0.0,
        "content_depth": score.content_depth,
        "citation_density": score.citation_density,
        "statistical_evidence": score.statistical_evidence,
        "expertise_signals": score.expertise_signals,
        "readability": score.readability,
        "topical_authority": score.topical_authority,
        "content_freshness": score.content_freshness,
        "multimedia_integration": score.multimedia_integration,
        "internal_linking": score.internal_linking,
        "mobile_friendliness": score.mobile_friendliness,
        "page_speed_signals": score.page_speed_signals,
        "trustworthiness": score.trustworthiness,
        "uniqueness": score.uniqueness,
    }


# ---------------------------------------------------------------------------
# Individual pillar evaluation helpers
# ---------------------------------------------------------------------------


def _check_metadata_freshness(soup: BeautifulSoup) -> bool:
    """Check for meta description, og:title, og:description, or last-modified."""
    has_meta_desc = soup.find("meta", attrs={"name": "description"}) is not None
    has_og_title = soup.find("meta", attrs={"property": "og:title"}) is not None
    has_og_desc = soup.find("meta", attrs={"property": "og:description"}) is not None
    has_last_modified = soup.find("meta", attrs={"http-equiv": re.compile(r"last-modified", re.I)}) is not None
    # Pass if at least two of the four signals are present.
    return sum([has_meta_desc, has_og_title, has_og_desc, has_last_modified]) >= 2


def _check_semantic_html(soup: BeautifulSoup) -> bool:
    """Check for proper HTML5 semantic elements."""
    semantic_tags = {"article", "section", "nav", "header", "footer", "main"}
    found = {tag for tag in semantic_tags if soup.find(tag) is not None}
    # Consider passing if at least 3 different semantic elements are used.
    return len(found) >= 3


def _check_structured_data(soup: BeautifulSoup) -> bool:
    """Check for JSON-LD / Schema.org markup."""
    ld_scripts = soup.find_all("script", attrs={"type": "application/ld+json"})
    return len(ld_scripts) > 0


def _measure_content_depth(soup: BeautifulSoup, html: str) -> float:
    """Ratio of visible text length to total HTML length."""
    cfg = get_config().geo16.normalization
    text = soup.get_text(separator=" ", strip=True)
    if not html:
        return 0.0
    ratio = len(text) / len(html)
    # Normalize: a ratio of ~0.3+ is very good for typical pages.
    return round(min(ratio / cfg.content_depth_divisor, 1.0), 4)


def _measure_citation_density(soup: BeautifulSoup, text: str, url: str) -> float:
    """Count outbound links to authoritative domains per 1000 words.

    Uses LLM-based domain classification with JSON caching instead of hardcoded lists.
    Falls back to config-based tiered scoring if classifier not available.
    """
    from geo_optimizer.domain_classifier import get_classifier

    cfg = get_config().geo16

    # Get the page's own domain to exclude self-links
    try:
        page_domain = urlparse(url).netloc.lower()
    except Exception:
        page_domain = ""

    word_count = len(text.split())
    if word_count == 0:
        return 0.0

    # Try to use domain classifier
    classifier = get_classifier()
    total_authority_weight = 0.0
    classified_count = 0

    for a_tag in soup.find_all("a", href=True):
        href = a_tag["href"]
        if not href.startswith("http"):
            continue
        try:
            domain = urlparse(href).netloc.lower()
        except Exception:
            continue

        # Skip self-referential links
        if domain == page_domain:
            continue

        # Get authority weight from classifier (uses cache + LLM)
        weight = classifier.get_authority_weight(domain)
        if weight > 0:
            total_authority_weight += weight
            classified_count += 1

    # Calculate weighted density
    if classified_count == 0:
        return 0.0

    density = (total_authority_weight / word_count) * 1000
    # Normalize: 3+ weighted authority per 1000 words is excellent
    normalization_divisor = cfg.normalization.citation_density_divisor
    return round(min(density / normalization_divisor, 1.0), 4)


def _measure_statistical_evidence(text: str) -> float:
    """Detect numbers, percentages, and statistical language in content."""
    cfg = get_config().geo16.normalization
    # Match percentages like 42%, dollar amounts, and standalone numbers.
    percentage_matches = re.findall(r"\d+(?:\.\d+)?%", text)
    number_matches = re.findall(r"\b\d{2,}\b", text)
    stat_keywords = re.findall(
        r"\b(?:average|median|mean|study|survey|research|data|statistic|percent|increase|decrease|growth|decline)\b",
        text,
        re.I,
    )

    word_count = max(len(text.split()), 1)
    evidence_count = len(percentage_matches) + len(stat_keywords) + len(number_matches) * 0.3
    density = (evidence_count / word_count) * 100
    # Normalize: ~3 evidence items per 100 words is strong.
    return round(min(density / cfg.statistical_evidence_divisor, 1.0), 4)


def _measure_expertise_signals(soup: BeautifulSoup) -> float:
    """Look for author attribution, credentials, and bylines."""
    signals = 0.0

    # Check for author meta tag
    if soup.find("meta", attrs={"name": "author"}):
        signals += 0.3

    # Check for common author markup patterns
    author_patterns = re.compile(r"author|byline|writer|contributor", re.I)
    author_elements = soup.find_all(class_=author_patterns) + soup.find_all(
        attrs={"rel": "author"}
    )
    if author_elements:
        signals += 0.3

    # Check for about/bio sections
    about_links = soup.find_all("a", href=re.compile(r"/about|/author|/bio", re.I))
    if about_links:
        signals += 0.2

    # Check for credential-like text (PhD, MD, etc.)
    text = soup.get_text()
    if re.search(r"\b(?:Ph\.?D|MD|MBA|CPA|JD|Professor|Dr\.)\b", text):
        signals += 0.2

    return round(min(signals, 1.0), 4)


def _measure_readability(text: str) -> float:
    """Simple readability heuristic based on average sentence and word length."""
    cfg = get_config().geo16
    sentences = re.split(r"[.!?]+", text)
    sentences = [s.strip() for s in sentences if s.strip()]
    if not sentences:
        return 0.0

    words = text.split()
    word_count = len(words)
    if word_count == 0:
        return 0.0

    avg_sentence_length = word_count / len(sentences)
    avg_word_length = sum(len(w) for w in words) / word_count

    # Approximate Flesch-Kincaid grade level (simplified).
    grade = 0.39 * avg_sentence_length + 11.8 * (avg_word_length / 5.0) - 15.59
    # Ideal grade level for web content: 6-10. Normalize inversely: lower grade = higher readability.
    if grade < 0:
        grade = 0
    # Score peaks at target grade, drops for very high or very low.
    score = max(0.0, 1.0 - abs(grade - cfg.readability_target_grade) / 12.0)
    return round(min(max(score, 0.0), 1.0), 4)


def _measure_topical_authority(soup: BeautifulSoup, text: str) -> float:
    """Estimate topical coverage breadth via heading variety and content length."""
    headings = soup.find_all(re.compile(r"^h[1-6]$"))
    heading_count = len(headings)
    word_count = len(text.split())

    # Long-form content with many headings signals authority.
    length_score = min(word_count / 2000, 1.0)
    heading_score = min(heading_count / 8, 1.0)
    return round((length_score * 0.6 + heading_score * 0.4), 4)


def _measure_content_freshness(text: str) -> float:
    """Detect recency signals from dates in content."""
    cfg = get_config().geo16
    # Look for year patterns (2020-2029 considered relatively fresh).
    years = re.findall(r"\b(20[2-9]\d)\b", text)
    if not years:
        return 0.2  # No date signals — mild penalty but not zero.
    max_year = max(int(y) for y in years)
    # Score based on how recent the most recent year is.
    recency = max(0.0, 1.0 - (cfg.content_freshness_reference_year - max_year) * cfg.content_freshness_decay)
    return round(min(recency, 1.0), 4)


def _measure_multimedia_integration(soup: BeautifulSoup) -> float:
    """Check for images with alt text, videos, and embeds."""
    images = soup.find_all("img")
    images_with_alt = [
        img for img in images if img.get("alt") and img["alt"].strip()
    ]
    video_tags = soup.find_all("video")
    iframes = soup.find_all("iframe")

    score = 0.0
    if images:
        alt_ratio = len(images_with_alt) / len(images)
        score += alt_ratio * 0.6
    if video_tags or iframes:
        score += 0.4

    return round(min(score, 1.0), 4)


def _measure_internal_linking(soup: BeautifulSoup, url: str) -> float:
    """Count internal links relative to total links."""
    try:
        page_domain = urlparse(url).netloc.lower()
    except Exception:
        page_domain = ""

    all_links = soup.find_all("a", href=True)
    if not all_links:
        return 0.0

    internal_count = 0
    for link in all_links:
        href = link["href"]
        if href.startswith("/") or href.startswith("#"):
            internal_count += 1
            continue
        try:
            link_domain = urlparse(href).netloc.lower()
            if link_domain == page_domain:
                internal_count += 1
        except Exception:
            pass

    # A healthy page has a good proportion of internal links.
    ratio = internal_count / len(all_links) if all_links else 0.0
    count_score = min(internal_count / 15, 1.0)
    return round((ratio * 0.4 + count_score * 0.6), 4)


def _check_mobile_friendliness(soup: BeautifulSoup) -> float:
    """Check for viewport meta tag and responsive design signals."""
    viewport = soup.find("meta", attrs={"name": "viewport"})
    if viewport:
        content = (viewport.get("content") or "").lower()
        if "width=device-width" in content:
            return 1.0
        return 0.6
    return 0.0


def _measure_page_speed_signals(soup: BeautifulSoup, html: str) -> float:
    """Estimate page speed quality from inline bloat and optimization hints."""
    score = 1.0

    # Penalize large inline style blocks.
    inline_styles = soup.find_all("style")
    total_inline_css = sum(len(s.get_text()) for s in inline_styles)
    if total_inline_css > 10000:
        score -= 0.3
    elif total_inline_css > 5000:
        score -= 0.15

    # Penalize large inline scripts.
    inline_scripts = [s for s in soup.find_all("script") if not s.get("src") and s.string]
    total_inline_js = sum(len(s.string) for s in inline_scripts if s.string)
    if total_inline_js > 20000:
        score -= 0.3
    elif total_inline_js > 10000:
        score -= 0.15

    # Reward lazy-loaded images.
    images = soup.find_all("img")
    lazy_images = [img for img in images if img.get("loading") == "lazy"]
    if images and len(lazy_images) / len(images) > 0.5:
        score += 0.1

    return round(min(max(score, 0.0), 1.0), 4)


def _measure_trustworthiness(soup: BeautifulSoup, url: str) -> float:
    """Check HTTPS, privacy policy links, and contact info."""
    score = 0.0

    # HTTPS
    if url.startswith("https://"):
        score += 0.4

    # Privacy policy / terms links
    privacy_links = soup.find_all("a", href=re.compile(r"privacy|terms|legal|policy", re.I))
    if privacy_links:
        score += 0.3

    # Contact information
    contact_links = soup.find_all("a", href=re.compile(r"contact|mailto:", re.I))
    if contact_links:
        score += 0.3

    return round(min(score, 1.0), 4)


def _measure_uniqueness() -> float:
    """Return placeholder uniqueness score.

    The actual uniqueness is evaluated via LLM in the analyzer module
    and updates the GEO16Score.uniqueness field after initial computation.
    This placeholder ensures the pillar is present in the initial score.
    """
    return 0.5


# ---------------------------------------------------------------------------
# Main evaluation entry point
# ---------------------------------------------------------------------------


def evaluate_geo16(html: str, markdown: str, url: str) -> GEO16Score:
    """Evaluate a page against all 16 GEO quality pillars.

    Args:
        html: Raw HTML of the page.
        markdown: Extracted markdown/text content of the page.
        url: The URL the page was fetched from.

    Returns:
        A populated GEO16Score with per-pillar scores and computed aggregates.
    """
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(separator=" ", strip=True)

    return GEO16Score(
        metadata_freshness=_check_metadata_freshness(soup),
        semantic_html=_check_semantic_html(soup),
        structured_data=_check_structured_data(soup),
        content_depth=_measure_content_depth(soup, html),
        citation_density=_measure_citation_density(soup, text, url),
        statistical_evidence=_measure_statistical_evidence(text),
        expertise_signals=_measure_expertise_signals(soup),
        readability=_measure_readability(text),
        topical_authority=_measure_topical_authority(soup, text),
        content_freshness=_measure_content_freshness(text),
        multimedia_integration=_measure_multimedia_integration(soup),
        internal_linking=_measure_internal_linking(soup, url),
        mobile_friendliness=_check_mobile_friendliness(soup),
        page_speed_signals=_measure_page_speed_signals(soup, html),
        trustworthiness=_measure_trustworthiness(soup, url),
        uniqueness=_measure_uniqueness(),
    )
