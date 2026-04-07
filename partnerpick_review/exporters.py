from __future__ import annotations

import json
import re
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from partnerpick_review.models import SynthesisResult
from partnerpick_review.url_ingest import ProductPage


DEFAULT_TZ = ZoneInfo("Asia/Seoul")


def build_output_dir_name(product_name: str, now: datetime | None = None) -> str:
    current = now or datetime.now(DEFAULT_TZ)
    date_part = current.strftime("%Y-%m-%d")
    slug = re.sub(r"[^\w가-힣\s-]", "", product_name, flags=re.UNICODE)
    slug = re.sub(r"\s+", "-", slug).strip("-").lower()
    slug = slug or "unknown-product"
    return f"{date_part}-{slug}"


def export_markdown_bundle(
    base_dir: str | Path,
    product: ProductPage,
    result: SynthesisResult,
    now: datetime | None = None,
) -> Path:
    root = Path(base_dir)
    output_dir = root / build_output_dir_name(product.product_name, now=now)
    output_dir.mkdir(parents=True, exist_ok=True)

    _write_text(output_dir / "product.md", _build_product_markdown(product))
    _write_text(output_dir / "reviews.md", _build_reviews_markdown(result))
    _write_text(output_dir / "blog.md", _build_blog_markdown(result))
    _write_text(output_dir / "sns.md", _build_sns_markdown(result))
    _write_text(output_dir / "youtube.md", _build_youtube_markdown(result))
    _write_text(output_dir / "shorts-tts.md", _build_shorts_markdown(result))
    _write_text(output_dir / "description.md", _build_description_markdown(result))
    _write_text(output_dir / "analysis.json", json.dumps(asdict(result), ensure_ascii=False, indent=2))

    return output_dir


def _build_product_markdown(product: ProductPage) -> str:
    lines = [
        f"# {product.product_name}",
        "",
        "## Source",
        f"- URL: {product.url}",
        f"- Brand: {product.brand or '-'}",
        f"- Price: {product.price or '-'} {product.currency or ''}".strip(),
        f"- Rating: {product.rating_value or '-'}",
        f"- Review Count: {product.review_count or '-'}",
        "",
        "## Description",
        product.description or "-",
        "",
        "## Images",
    ]
    if product.image_urls:
        lines.extend(f"- {url}" for url in product.image_urls)
    else:
        lines.append("-")
    lines.extend(["", "## Extraction Notes"])
    lines.extend(f"- {note}" for note in product.extraction_notes)
    return "\n".join(lines) + "\n"


def _build_reviews_markdown(result: SynthesisResult) -> str:
    lines = [
        f"# Selected Reviews for {result.product_name}",
        "",
        f"- Total Reviews Seen: {result.total_reviews}",
        f"- Selected Reviews: {result.selected_reviews}",
        f"- Top Keywords: {', '.join(keyword for keyword, _ in result.top_keywords[:10])}",
        "",
    ]
    for item in result.selected_review_details:
        lines.extend(
            [
                f"## {item['review_id']}",
                f"- Rating: {item['rating']}",
                f"- Keywords: {', '.join(item['keywords'])}",
                f"- Topics: {', '.join(item['dominant_topics'])}",
                f"- Images: {', '.join(item['image_urls']) if item['image_urls'] else '-'}",
                "",
                item["text"],
                "",
            ]
        )
    return "\n".join(lines)


def _build_blog_markdown(result: SynthesisResult) -> str:
    blog = result.content_bundle["blog"]
    return "\n".join(
        [
            f"# {blog['title']}",
            "",
            blog["intro"],
            "",
            blog["body"],
            "",
            "## Tags",
            ", ".join(blog["tags"]),
            "",
        ]
    )


def _build_sns_markdown(result: SynthesisResult) -> str:
    sns = result.content_bundle["sns"]
    return "\n".join(
        [
            f"# {result.product_name} SNS",
            "",
            "## Caption",
            sns["caption"],
            "",
            "## Short Caption",
            sns["short_caption"],
            "",
            "## Hashtags",
            " ".join(sns["hashtags"]),
            "",
        ]
    )


def _build_youtube_markdown(result: SynthesisResult) -> str:
    youtube = result.content_bundle["youtube"]
    return "\n".join(
        [
            f"# {youtube['title']}",
            "",
            "## Hook",
            youtube["hook"],
            "",
            "## Script",
            youtube["script"],
            "",
        ]
    )


def _build_shorts_markdown(result: SynthesisResult) -> str:
    shorts = result.content_bundle["shorts_tts"]
    return "\n".join(
        [
            f"# {result.product_name} Shorts TTS",
            "",
            f"- Duration Hint: {shorts['duration_hint']}",
            "",
            "## TTS Script",
            shorts["tts_script"],
            "",
            "## Overlay Lines",
            *[f"- {line}" for line in shorts["overlay_lines"]],
            "",
        ]
    )


def _build_description_markdown(result: SynthesisResult) -> str:
    description = result.content_bundle["description"]
    return "\n".join(
        [
            f"# {result.product_name} Description",
            "",
            description["text"],
            "",
        ]
    )


def _write_text(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
