# ABOUTME: LLM-based domain classification with JSON caching for citation authority scoring.
# ABOUTME: Classifies external domains into authority tiers instead of hardcoding lists in config.
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, ClassVar

from pydantic import BaseModel

logger = logging.getLogger(__name__)

# Project-level cache (committed to git)
_CACHE_DIR = Path(__file__).parent.parent.parent / "domain_cache"
_CACHE_FILE = _CACHE_DIR / "classifications.json"


class DomainClassification(BaseModel):
    """Result of classifying a single domain."""

    domain: str
    category: str  # academic, government, news, industry, reference, community, blog, social, excluded, unknown
    authority_weight: float  # 0.0 to 1.0
    reason: str = ""


# Category to authority weight mapping
_CATEGORY_WEIGHTS: ClassVar[dict[str, float]] = {
    "academic": 1.0,
    "government": 1.0,
    "reference": 0.7,
    "news": 0.8,
    "industry": 0.6,
    "community": 0.5,
    "blog": 0.4,
    "commercial": 0.3,
    "social": 0.1,
    "excluded": 0.0,
    "unknown": 0.2,
}


class DomainClassifier:
    """Classifies domains using LLM with JSON caching.

    Uses a project-level cache (committed to git) with pre-populated
    authoritative domains. New domains are added via LLM classification
    when needed.
    """

    def __init__(self, llm_client: Any | None = None) -> None:
        self._llm = llm_client
        self._cache: dict[str, DomainClassification] = {}
        self._load_cache()

    def _load_cache(self) -> None:
        """Load cached classifications from project-level JSON file."""
        if _CACHE_FILE.exists():
            try:
                with open(_CACHE_FILE) as f:
                    data = json.load(f)
                for category, domains in data.items():
                    if category.startswith("_"):
                        continue
                    for domain, info in domains.items():
                        if isinstance(info, dict):
                            self._cache[domain.lower()] = DomainClassification(
                                domain=domain.lower(),
                                category=category,
                                authority_weight=info.get("weight", _CATEGORY_WEIGHTS.get(category, 0.2)),
                                reason=info.get("reason", ""),
                            )
                logger.debug("Loaded %d cached domain classifications", len(self._cache))
            except Exception as e:
                logger.warning("Failed to load domain cache: %s", e)

    def _save_cache(self) -> None:
        """Save cache back to project-level JSON file."""
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        try:
            # Group by category for readable JSON
            categorized: dict[str, dict[str, dict]] = {
                "academic": {},
                "government": {},
                "reference": {},
                "news": {},
                "industry": {},
                "community": {},
                "blog": {},
                "social": {},
                "excluded": {},
                "unknown": {},
            }
            for domain, cls in self._cache.items():
                if cls.category not in categorized:
                    categorized[cls.category] = {}
                categorized[cls.category][domain] = {
                    "weight": cls.authority_weight,
                    "reason": cls.reason,
                }

            # Add metadata
            result = {
                "_comment": "Domain classifications for GEO citation scoring. Auto-updated by LLM.",
                "_version": 1,
                **categorized,
            }

            with open(_CACHE_FILE, "w") as f:
                json.dump(result, f, indent=2, sort_keys=False)
        except Exception as e:
            logger.warning("Failed to save domain cache: %s", e)

    def get_authority_weight(self, domain: str) -> float:
        """Get the authority weight for a domain.

        Uses cache if available, otherwise returns default for unknown.
        Does NOT trigger LLM classification (that's async).
        """
        cached = self._cache.get(domain.lower())
        if cached:
            return cached.authority_weight

        # Check for partial matches (subdomains, paths)
        domain_lower = domain.lower()
        for cached_domain, cls in self._cache.items():
            # Check if this is a subdomain or path variant
            if domain_lower.endswith(cached_domain) or cached_domain.endswith(domain_lower):
                return cls.authority_weight

        return _CATEGORY_WEIGHTS.get("unknown", 0.2)

    def get_cached(self, domain: str) -> DomainClassification | None:
        """Get a cached classification without LLM lookup."""
        return self._cache.get(domain.lower())

    async def classify(self, domain: str) -> DomainClassification:
        """Classify a domain using cache or LLM.

        Args:
            domain: The domain to classify (e.g., "github.com").

        Returns:
            A DomainClassification with category, authority weight, and reason.
        """
        domain = domain.lower()

        # Check cache first
        if domain in self._cache:
            return self._cache[domain]

        # Use LLM if available
        if self._llm:
            result = await self._llm_classify(domain)
            self._cache[domain] = result
            self._save_cache()
            return result

        # Fallback to unknown
        result = DomainClassification(
            domain=domain,
            category="unknown",
            authority_weight=_CATEGORY_WEIGHTS["unknown"],
            reason="Not classified",
        )
        self._cache[domain] = result
        return result

    async def _llm_classify(self, domain: str) -> DomainClassification:
        """Use LLM to classify an unknown domain."""
        from geo_optimizer.prompts import load_prompt

        tool = {
            "type": "function",
            "name": "classify_domain",
            "description": "Classify a web domain into an authority category for citation scoring.",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "enum": list(_CATEGORY_WEIGHTS.keys()),
                        "description": "The category that best fits this domain.",
                    },
                    "reason": {
                        "type": "string",
                        "description": "Brief explanation of why this category was chosen.",
                    },
                },
                "required": ["category", "reason"],
                "additionalProperties": False,
            },
            "strict": True,
        }

        try:
            from geo_optimizer.config import get_config

            task_cfg = get_config().llm.strategy_scoring
            result = await self._llm.function_call(
                instructions="Classify this domain for citation authority: "
                + "academic(1.0), government(1.0), news(0.8), reference(0.7), "
                + "industry(0.6), community(0.5), blog(0.4), commercial(0.3), "
                + "social(0.1), excluded(0.0). Pick the best fit.",
                prompt=f"Domain: {domain}",
                tool=tool,
                model=task_cfg.model,
                reasoning_effort="low",
            )
            category = result.get("category", "unknown")
            return DomainClassification(
                domain=domain,
                category=category,
                authority_weight=_CATEGORY_WEIGHTS.get(category, 0.2),
                reason=result.get("reason", "LLM classified"),
            )
        except Exception as e:
            logger.warning("LLM domain classification failed for %s: %s", domain, e)
            return DomainClassification(
                domain=domain,
                category="unknown",
                authority_weight=0.2,
                reason=f"Classification failed: {type(e).__name__}",
            )


# Singleton instance
_classifier: DomainClassifier | None = None


def get_classifier(llm_client: Any | None = None) -> DomainClassifier:
    """Get the singleton domain classifier."""
    global _classifier
    if _classifier is None:
        _classifier = DomainClassifier(llm_client)
    elif llm_client and _classifier._llm is None:
        _classifier._llm = llm_client
    return _classifier


def reset_classifier() -> None:
    """Reset the singleton (useful for testing)."""
    global _classifier
    _classifier = None
