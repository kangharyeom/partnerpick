from __future__ import annotations

import re
from collections import Counter

from partnerpick_review.models import Review


STOPWORDS = {
    "그리고",
    "그냥",
    "너무",
    "정말",
    "진짜",
    "아주",
    "약간",
    "조금",
    "사용",
    "제품",
    "구매",
    "이번",
    "이건",
    "이거",
    "같아요",
    "있어요",
    "합니다",
    "좋아요",
    "입니다",
    "watch",
    "apple",
}


TOPIC_LEXICON = {
    "battery": ["배터리", "충전", "지속", "사용시간", "하루", "전력"],
    "design": ["디자인", "예쁨", "예쁘", "마감", "색상", "착용감", "밴드"],
    "performance": ["성능", "속도", "반응", "부드럽", "앱", "연동", "센서"],
    "display": ["화면", "디스플레이", "밝기", "시인성"],
    "value": ["가성비", "가격", "비싸", "할인", "가치"],
    "fitness": ["운동", "심박수", "수면", "건강", "헬스", "트래킹"],
}


def normalize_text(text: str) -> str:
    collapsed = re.sub(r"\s+", " ", text).strip().lower()
    return collapsed


def tokenize(text: str) -> list[str]:
    cleaned = re.sub(r"[^0-9a-zA-Z가-힣\s]", " ", normalize_text(text))
    tokens = [token for token in cleaned.split() if len(token) > 1 and token not in STOPWORDS]
    return tokens


def extract_keywords(text: str, limit: int = 8) -> list[str]:
    counts = Counter(tokenize(text))
    return [word for word, _ in counts.most_common(limit)]


def score_topics(review: Review) -> dict[str, int]:
    text = normalize_text(f"{review.title} {review.text}")
    scores: dict[str, int] = {}

    for topic, lexicon in TOPIC_LEXICON.items():
        scores[topic] = sum(text.count(term.lower()) for term in lexicon)

    return scores


def dominant_topics(topic_scores: dict[str, int]) -> list[str]:
    positive_topics = [(topic, score) for topic, score in topic_scores.items() if score > 0]
    positive_topics.sort(key=lambda item: item[1], reverse=True)
    return [topic for topic, _ in positive_topics[:3]]


def extract_tone_markers(text: str) -> list[str]:
    markers: list[str] = []
    normalized = normalize_text(text)

    if "추천" in normalized:
        markers.append("recommendation")
    if "아쉬" in normalized or "단점" in normalized:
        markers.append("balanced")
    if "매우" in normalized or "정말" in normalized:
        markers.append("emphatic")
    if "처음" in normalized or "입문" in normalized:
        markers.append("beginner_friendly")

    return markers


def build_style_profile(text: str) -> dict[str, object]:
    normalized = normalize_text(text)
    sentences = [sentence.strip() for sentence in re.split(r"[.!?]\s*|[。！？]\s*", text) if sentence.strip()]
    words = tokenize(text)

    recommendation_terms = sum(normalized.count(term) for term in ["추천", "좋아요", "만합니다"])
    caution_terms = sum(normalized.count(term) for term in ["아쉬", "단점", "다만", "주의"])
    softening_terms = sum(normalized.count(term) for term in ["같아요", "느껴", "보여요", "편입니다"])

    average_sentence_length = round(sum(len(sentence) for sentence in sentences) / len(sentences), 1) if sentences else 0.0

    return {
        "sentence_count": len(sentences),
        "average_sentence_length": average_sentence_length,
        "recommendation_bias": recommendation_terms,
        "caution_bias": caution_terms,
        "softening_bias": softening_terms,
        "has_exclamation": "!" in text,
        "word_count": len(words),
    }
