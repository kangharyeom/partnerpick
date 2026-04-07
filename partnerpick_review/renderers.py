from __future__ import annotations

from partnerpick_review.models import ReviewAnalysis


TOPIC_LABELS = {
    "battery": "배터리 사용감",
    "design": "디자인과 착용감",
    "performance": "성능과 반응 속도",
    "display": "화면 시인성",
    "value": "가격 대비 체감",
    "fitness": "운동/건강 기능",
}


def _topic_label(topic: str) -> str:
    return TOPIC_LABELS.get(topic, topic)


def _join_keywords(top_keywords: list[tuple[str, int]], limit: int = 5) -> str:
    return ", ".join(keyword for keyword, _ in top_keywords[:limit])


def _build_topic_bullets(ordered_topics: list[str], topic_summary: dict[str, list[str]], limit: int = 2) -> list[str]:
    bullets: list[str] = []
    for topic in ordered_topics:
        snippets = topic_summary.get(topic, [])[:limit]
        if not snippets:
            continue
        bullets.append(f"{_topic_label(topic)}: {' / '.join(snippets)}")
    return bullets


def render_blog_post(
    product_name: str,
    top_keywords: list[tuple[str, int]],
    ordered_topics: list[str],
    topic_summary: dict[str, list[str]],
    synthesized_review: str,
) -> dict[str, object]:
    sections = _build_topic_bullets(ordered_topics, topic_summary)
    body = "\n\n".join(
        [
            f"{product_name} 관련 리뷰를 여러 건 비교해보면 반복적으로 언급되는 포인트가 꽤 선명하다.",
            f"가장 자주 보인 키워드는 {_join_keywords(top_keywords, limit=6)} 정도였고, 실제로는 스펙보다 사용감 중심의 언급이 많았다.",
            *sections,
            "최종 정리:",
            synthesized_review.split("정리 문장:\n", maxsplit=1)[-1],
            "이 글은 다수 리뷰를 재가공한 요약 콘텐츠이며, 구매 전에는 실제 상품 페이지의 최신 정보와 조건을 함께 확인하는 편이 좋다.",
        ]
    )
    return {
        "title": f"{product_name} 리뷰 정리 | 많이 언급된 장점과 체크 포인트",
        "intro": f"{product_name} 실사용 리뷰를 모아 장점, 아쉬운 점, 구매 전에 볼 포인트를 정리했다.",
        "body": body,
        "tags": [product_name, "리뷰정리", "구매가이드", "제휴홍보"],
    }


def render_sns_post(product_name: str, top_keywords: list[tuple[str, int]], ordered_topics: list[str]) -> dict[str, object]:
    keywords = _join_keywords(top_keywords, limit=4)
    topic_labels = ", ".join(_topic_label(topic) for topic in ordered_topics[:3])
    caption = (
        f"{product_name} 후기들을 모아보면 많이 나오는 포인트는 {topic_labels} 쪽이다. "
        f"핵심 키워드는 {keywords}. 구매 전에 한 번씩 체크해볼 만한 내용만 짧게 정리했다."
    )
    hashtags = [
        f"#{product_name.replace(' ', '')}",
        "#제품리뷰",
        "#구매가이드",
        "#추천템",
        "#제휴링크",
    ]
    return {
        "caption": caption,
        "short_caption": f"{product_name} 리뷰 핵심만 보면 {keywords}",
        "hashtags": hashtags,
    }


def render_youtube_script(
    product_name: str,
    ordered_topics: list[str],
    topic_summary: dict[str, list[str]],
    synthesized_review: str,
) -> dict[str, object]:
    hook = f"{product_name}, 실제 후기들에서 가장 많이 나온 얘기만 빠르게 정리해보겠습니다."
    topic_lines = _build_topic_bullets(ordered_topics, topic_summary, limit=1)
    script = "\n".join(
        [
            hook,
            "먼저 공통적으로 많이 언급된 포인트입니다.",
            *[f"- {line}" for line in topic_lines],
            "이런 흐름으로 보면 장점만 있는 제품이라기보다, 사용 목적에 따라 체감 포인트가 분명히 갈리는 편입니다.",
            synthesized_review.split("정리 문장:\n", maxsplit=1)[-1],
            "설명란에는 핵심 포인트와 관련 링크를 정리해두겠습니다.",
        ]
    )
    return {
        "title": f"{product_name} 리뷰 요약 | 사람들이 실제로 많이 말한 포인트",
        "hook": hook,
        "script": script,
    }


def render_shorts_tts(product_name: str, ordered_topics: list[str], top_keywords: list[tuple[str, int]]) -> dict[str, object]:
    topic_labels = ", ".join(_topic_label(topic) for topic in ordered_topics[:3])
    keywords = _join_keywords(top_keywords, limit=3)
    tts = (
        f"{product_name} 리뷰를 모아보면 핵심은 {topic_labels}입니다. "
        f"자주 나온 키워드는 {keywords}. "
        f"구매 전에는 본인 사용 패턴에 맞는 포인트인지 먼저 확인하는 게 좋습니다."
    )
    return {
        "tts_script": tts,
        "duration_hint": "20-30초",
        "overlay_lines": [
            f"{product_name} 리뷰 핵심",
            topic_labels,
            f"키워드: {keywords}",
        ],
    }


def render_description(
    product_name: str,
    ordered_topics: list[str],
    top_keywords: list[tuple[str, int]],
) -> dict[str, object]:
    lines = [
        f"{product_name} 관련 다수 리뷰를 비교해 핵심 포인트를 정리했습니다.",
        f"주요 체크 포인트: {', '.join(_topic_label(topic) for topic in ordered_topics[:3])}",
        f"주요 키워드: {_join_keywords(top_keywords, limit=5)}",
        "본문과 링크는 참고용이며, 최종 구매 전에는 판매 페이지 조건을 직접 확인하세요.",
        "#제휴홍보 #리뷰정리 #구매가이드",
    ]
    return {"text": "\n".join(lines)}


def build_content_bundle(
    product_name: str,
    analyses: list[ReviewAnalysis],
    top_keywords: list[tuple[str, int]],
    topic_summary: dict[str, list[str]],
    synthesized_review: str,
) -> dict[str, object]:
    topic_counts: dict[str, int] = {}
    for analysis in analyses:
        for topic in analysis.dominant_topics:
            topic_counts[topic] = topic_counts.get(topic, 0) + 1

    ordered_topics = [topic for topic, _ in sorted(topic_counts.items(), key=lambda item: item[1], reverse=True)]

    return {
        "blog": render_blog_post(product_name, top_keywords, ordered_topics, topic_summary, synthesized_review),
        "sns": render_sns_post(product_name, top_keywords, ordered_topics),
        "youtube": render_youtube_script(product_name, ordered_topics, topic_summary, synthesized_review),
        "shorts_tts": render_shorts_tts(product_name, ordered_topics, top_keywords),
        "description": render_description(product_name, ordered_topics, top_keywords),
    }
