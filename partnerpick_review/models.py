from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class Review:
    source: str
    product_name: str
    review_id: str
    author_id: str
    rating: float
    title: str
    text: str
    image_urls: list[str] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class ReviewAnalysis:
    review: Review
    keywords: list[str]
    topic_scores: dict[str, int]
    dominant_topics: list[str]
    tone_markers: list[str]
    style_profile: dict[str, object]


@dataclass(slots=True)
class SynthesisResult:
    product_name: str
    total_reviews: int
    selected_reviews: int
    top_keywords: list[tuple[str, int]]
    topic_summary: dict[str, list[str]]
    synthesized_review: str
    selected_review_ids: list[str]
    selected_review_details: list[dict[str, object]]
    content_bundle: dict[str, object]
