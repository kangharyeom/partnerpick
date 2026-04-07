from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from partnerpick_review.keywords import (
    build_style_profile,
    dominant_topics,
    extract_keywords,
    extract_tone_markers,
    score_topics,
)
from partnerpick_review.models import Review, ReviewAnalysis, SynthesisResult
from partnerpick_review.renderers import build_content_bundle


def load_reviews(path: str | Path) -> list[Review]:
    raw_items = json.loads(Path(path).read_text(encoding="utf-8"))
    reviews: list[Review] = []

    for item in raw_items:
        reviews.append(
            Review(
                source=item["source"],
                product_name=item["product_name"],
                review_id=item["review_id"],
                author_id=item.get("author_id", "unknown"),
                rating=float(item.get("rating", 0)),
                title=item.get("title", ""),
                text=item.get("text", ""),
                image_urls=item.get("image_urls", []),
                metadata=item.get("metadata", {}),
            )
        )

    return reviews


def analyze_review(review: Review) -> ReviewAnalysis:
    topic_scores = score_topics(review)
    return ReviewAnalysis(
        review=review,
        keywords=extract_keywords(f"{review.title} {review.text}"),
        topic_scores=topic_scores,
        dominant_topics=dominant_topics(topic_scores),
        tone_markers=extract_tone_markers(review.text),
        style_profile=build_style_profile(review.text),
    )


def select_top_reviews(reviews: list[Review], top_n: int = 5) -> list[Review]:
    def review_score(item: Review) -> tuple[float, int, int]:
        text_length = len(item.text.strip())
        image_bonus = len(item.image_urls)
        return (item.rating, image_bonus, text_length)

    return sorted(reviews, key=review_score, reverse=True)[:top_n]


def analyze_reviews(reviews: list[Review]) -> list[ReviewAnalysis]:
    return [analyze_review(review) for review in reviews]


def build_topic_summary(analyses: list[ReviewAnalysis]) -> dict[str, list[str]]:
    summary: dict[str, list[str]] = defaultdict(list)

    for analysis in analyses:
        excerpt = analysis.review.text.strip().replace("\n", " ")
        short_excerpt = excerpt[:110] + ("..." if len(excerpt) > 110 else "")
        for topic in analysis.dominant_topics:
            summary[topic].append(short_excerpt)

    return dict(summary)


def synthesize_review(product_name: str, analyses: list[ReviewAnalysis], total_reviews: int) -> SynthesisResult:
    keyword_counter: Counter[str] = Counter()
    topic_counter: Counter[str] = Counter()
    tone_counter: Counter[str] = Counter()
    style_totals: Counter[str] = Counter()

    for analysis in analyses:
        keyword_counter.update(analysis.keywords)
        topic_counter.update(analysis.dominant_topics)
        tone_counter.update(analysis.tone_markers)
        style_totals.update(
            {
                "recommendation_bias": int(analysis.style_profile["recommendation_bias"]),
                "caution_bias": int(analysis.style_profile["caution_bias"]),
                "softening_bias": int(analysis.style_profile["softening_bias"]),
                "average_sentence_length": int(float(analysis.style_profile["average_sentence_length"])),
            }
        )

    top_keywords = keyword_counter.most_common(10)
    ordered_topics = [topic for topic, _ in topic_counter.most_common(3)]
    topic_summary = build_topic_summary(analyses)

    style_prefix = "담백하고 비교형"
    if tone_counter["recommendation"] >= 2 or style_totals["recommendation_bias"] >= 2:
        style_prefix = "추천 중심의 실사용형"
    elif tone_counter["balanced"] >= 2 or style_totals["caution_bias"] >= 2:
        style_prefix = "장단점 균형형"
    elif style_totals["softening_bias"] >= 2:
        style_prefix = "부드럽고 완곡한 설명형"

    topic_lines = []
    topic_labels = {
        "battery": "배터리 사용 시간",
        "design": "디자인과 착용감",
        "performance": "성능과 반응 속도",
        "display": "화면 시인성",
        "value": "가격 대비 만족도",
        "fitness": "운동/건강 기능",
    }

    for topic in ordered_topics:
        label = topic_labels.get(topic, topic)
        snippets = topic_summary.get(topic, [])[:2]
        if snippets:
            topic_lines.append(f"- {label}: " + " / ".join(snippets))

    dominant_topic_text = ", ".join(topic_labels.get(topic, topic) for topic in ordered_topics)
    if not dominant_topic_text:
        dominant_topic_text = "전반적인 사용 경험"

    closing_sentence = (
        f"{product_name}는 전반적으로 {dominant_topic_text}에 대한 언급이 많았고, "
        "실사용 기준에서 장점과 아쉬운 점이 함께 언급되는 편이다. "
        "구매 전에는 배터리 체감, 착용감, 연동 안정성처럼 반복적으로 등장한 포인트를 우선 확인하는 방식이 적절하다."
    )

    synthesized_review = "\n".join(
        [
            f"[{product_name} 리뷰 인사이트 요약]",
            f"{total_reviews}개의 동종 제품 리뷰 중 대표성이 높은 {len(analyses)}개를 분석했다.",
            f"문체는 특정 개인을 재현하지 않고, 다수 리뷰에서 관찰된 표현 강도와 설명 방식만 추상화해 {style_prefix} 톤으로 정리했다.",
            "핵심 포인트:",
            *topic_lines,
            "정리 문장:",
            closing_sentence,
        ]
    )

    selected_review_details = [
        {
            "review_id": analysis.review.review_id,
            "source": analysis.review.source,
            "rating": analysis.review.rating,
            "title": analysis.review.title,
            "text": analysis.review.text,
            "image_urls": analysis.review.image_urls,
            "keywords": analysis.keywords,
            "dominant_topics": analysis.dominant_topics,
            "tone_markers": analysis.tone_markers,
            "style_profile": analysis.style_profile,
        }
        for analysis in analyses
    ]

    content_bundle = build_content_bundle(
        product_name=product_name,
        analyses=analyses,
        top_keywords=top_keywords,
        topic_summary=topic_summary,
        synthesized_review=synthesized_review,
    )

    return SynthesisResult(
        product_name=product_name,
        total_reviews=total_reviews,
        selected_reviews=len(analyses),
        top_keywords=top_keywords,
        topic_summary=topic_summary,
        synthesized_review=synthesized_review,
        selected_review_ids=[analysis.review.review_id for analysis in analyses],
        selected_review_details=selected_review_details,
        content_bundle=content_bundle,
    )


def run_pipeline(path: str | Path, top_n: int = 5) -> SynthesisResult:
    reviews = load_reviews(path)
    if not reviews:
        raise ValueError("No reviews found in input file.")

    selected_reviews = select_top_reviews(reviews, top_n=top_n)
    analyses = analyze_reviews(selected_reviews)
    return synthesize_review(reviews[0].product_name, analyses, total_reviews=len(reviews))
