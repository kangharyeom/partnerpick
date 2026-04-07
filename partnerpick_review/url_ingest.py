from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

import requests
from bs4 import BeautifulSoup

from partnerpick_review.domain_adapters import AdapterResult, get_domain_adapter
from partnerpick_review.models import Review


USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/135.0.0.0 Safari/537.36"
)

BOILERPLATE_REVIEW_PHRASES = (
    "상품리뷰 운영원칙",
    "동일한 상품에 대해 작성된 상품 리뷰로",
    "등록된 상품평이 없습니다",
    "판매자는 다를 수 있습니다",
)


class FetchBlockedError(RuntimeError):
    def __init__(self, url: str, status_code: int, message: str = "") -> None:
        detail = message or f"Access blocked for {url} with status {status_code}"
        super().__init__(detail)
        self.url = url
        self.status_code = status_code


@dataclass(slots=True)
class ProductPage:
    url: str
    product_name: str
    title: str
    description: str
    brand: str = ""
    price: str = ""
    currency: str = ""
    image_urls: list[str] = field(default_factory=list)
    rating_value: str = ""
    review_count: str = ""
    reviews: list[Review] = field(default_factory=list)
    extraction_notes: list[str] = field(default_factory=list)


def fetch_html(url: str, timeout: int = 20) -> str:
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
    if response.status_code in {401, 403}:
        raise FetchBlockedError(url, response.status_code, "Remote site blocked automated access.")
    response.raise_for_status()
    if not response.encoding or response.encoding.lower() == "iso-8859-1":
        response.encoding = response.apparent_encoding or "utf-8"
    return response.text


def parse_product_page(url: str, html: str) -> ProductPage:
    soup = BeautifulSoup(html, "html.parser")
    product = _extract_from_domain_adapter(url, soup)

    if product is None:
        product = _extract_from_json_ld(url, soup)

    if product is None:
        product = _extract_from_html(url, soup)
        product.extraction_notes.append("json-ld-product-not-found")

    if not product.reviews:
        product.reviews = _extract_reviews_from_html(url, soup, product.product_name or product.title)
        if product.reviews:
            product.extraction_notes.append("html-review-heuristic-used")
        else:
            product.extraction_notes.append("review-extraction-limited")

    if not product.product_name:
        product.product_name = product.title or "unknown-product"

    return product


def _extract_from_domain_adapter(url: str, soup: BeautifulSoup) -> ProductPage | None:
    adapter = get_domain_adapter(url)
    if adapter is None:
        return None

    result = adapter.extract(url, soup, fetch_html)
    if result is None:
        return None

    return _build_product_page_from_adapter(url, result)


def _build_product_page_from_adapter(url: str, result: AdapterResult) -> ProductPage:
    return ProductPage(
        url=url,
        product_name=_clean_text(result.product_name),
        title=_clean_text(result.product_name),
        description=_clean_text(result.description),
        brand=_clean_text(result.brand),
        price=_clean_text(result.price),
        currency=_clean_text(result.currency),
        image_urls=result.image_urls or [],
        rating_value=_clean_text(result.rating_value),
        review_count=_clean_text(result.review_count),
        reviews=result.reviews or [],
        extraction_notes=result.notes or [],
    )


def _extract_from_json_ld(url: str, soup: BeautifulSoup) -> ProductPage | None:
    scripts = soup.find_all("script", attrs={"type": "application/ld+json"})
    for script in scripts:
        raw = script.string or script.get_text(strip=True)
        if not raw:
            continue
        for candidate in _iter_json_candidates(raw):
            product_data = _find_product_node(candidate)
            if not product_data:
                continue
            return _build_product_page_from_schema(url, product_data)
    return None


def _iter_json_candidates(raw: str) -> list[Any]:
    try:
        parsed = json.loads(raw)
        return [parsed]
    except json.JSONDecodeError:
        pass

    cleaned = raw.strip()
    cleaned = re.sub(r"/\*.*?\*/", "", cleaned, flags=re.S)
    cleaned = re.sub(r"^\s*//.*$", "", cleaned, flags=re.M)
    try:
        parsed = json.loads(cleaned)
        return [parsed]
    except json.JSONDecodeError:
        return []


def _find_product_node(node: Any) -> dict[str, Any] | None:
    if isinstance(node, list):
        for item in node:
            found = _find_product_node(item)
            if found:
                return found
        return None

    if not isinstance(node, dict):
        return None

    if "@graph" in node:
        found = _find_product_node(node["@graph"])
        if found:
            return found

    node_type = node.get("@type")
    if isinstance(node_type, list):
        is_product = "Product" in node_type
    else:
        is_product = node_type == "Product"

    if is_product:
        return node

    for value in node.values():
        found = _find_product_node(value)
        if found:
            return found

    return None


def _build_product_page_from_schema(url: str, data: dict[str, Any]) -> ProductPage:
    offers = data.get("offers") or {}
    if isinstance(offers, list):
        offers = offers[0] if offers else {}

    aggregate_rating = data.get("aggregateRating") or {}
    reviews = _reviews_from_schema(url, data.get("review"), data.get("name", ""))

    image_urls = data.get("image") or []
    if isinstance(image_urls, str):
        image_urls = [image_urls]

    return ProductPage(
        url=url,
        product_name=_clean_text(data.get("name", "")),
        title=_clean_text(data.get("name", "")),
        description=_clean_text(data.get("description", "")),
        brand=_extract_brand(data.get("brand")),
        price=_clean_text(str(offers.get("price", ""))),
        currency=_clean_text(str(offers.get("priceCurrency", ""))),
        image_urls=image_urls,
        rating_value=_clean_text(str(aggregate_rating.get("ratingValue", ""))),
        review_count=_clean_text(str(aggregate_rating.get("reviewCount", ""))),
        reviews=reviews,
        extraction_notes=["json-ld-product-used"],
    )


def _extract_from_html(url: str, soup: BeautifulSoup) -> ProductPage:
    title_tag = soup.title.get_text(strip=True) if soup.title else ""
    h1 = soup.find("h1")
    meta_description = soup.find("meta", attrs={"name": "description"}) or soup.find(
        "meta", attrs={"property": "og:description"}
    )
    meta_title = soup.find("meta", attrs={"property": "og:title"})
    meta_image = soup.find("meta", attrs={"property": "og:image"})
    product_name = (
        _clean_text(meta_title.get("content", "")) if meta_title else ""
    ) or (h1.get_text(strip=True) if h1 else "") or title_tag
    description = _clean_text(meta_description.get("content", "")) if meta_description else ""
    image_urls = [meta_image.get("content", "")] if meta_image and meta_image.get("content") else []

    return ProductPage(
        url=url,
        product_name=_clean_text(product_name),
        title=_clean_text(title_tag or product_name),
        description=description,
        image_urls=image_urls,
    )


def _reviews_from_schema(url: str, review_data: Any, product_name: str) -> list[Review]:
    items: list[dict[str, Any]] = []
    if isinstance(review_data, list):
        items = [item for item in review_data if isinstance(item, dict)]
    elif isinstance(review_data, dict):
        items = [review_data]

    reviews: list[Review] = []
    for index, item in enumerate(items, start=1):
        review_rating = item.get("reviewRating") or {}
        author = item.get("author") or {}
        author_name = author.get("name", "") if isinstance(author, dict) else str(author)
        image_urls = item.get("image") or []
        if isinstance(image_urls, str):
            image_urls = [image_urls]

        body = _clean_text(item.get("reviewBody", ""))
        title = _clean_text(item.get("name", ""))
        if not body:
            continue

        reviews.append(
            Review(
                source=url,
                product_name=_clean_text(product_name),
                review_id=_clean_text(str(item.get("@id", f"schema-review-{index}"))),
                author_id=_clean_text(author_name or f"author-{index}"),
                rating=float(review_rating.get("ratingValue", 0) or 0),
                title=title,
                text=body,
                image_urls=image_urls,
                metadata={"extraction": "json-ld"},
            )
        )

    return reviews


def _extract_reviews_from_html(url: str, soup: BeautifulSoup, product_name: str) -> list[Review]:
    review_candidates = soup.select(
        '[class*="review"], [id*="review"], [data-testid*="review"], [data-hook*="review"]'
    )
    reviews: list[Review] = []

    for index, node in enumerate(review_candidates, start=1):
        text = _clean_text(node.get_text(" ", strip=True))
        if len(text) < 40:
            continue
        if _is_boilerplate_review_text(text):
            continue

        title_node = node.find(["h2", "h3", "h4", "strong"])
        rating_node = node.find(attrs={"aria-label": re.compile(r"star|rating", re.I)})
        image_nodes = node.find_all("img")
        images = [img.get("src", "") for img in image_nodes if img.get("src")]
        rating = _extract_numeric_rating(rating_node.get("aria-label", "")) if rating_node else 0.0

        reviews.append(
            Review(
                source=url,
                product_name=product_name,
                review_id=f"html-review-{index}",
                author_id=f"html-author-{index}",
                rating=rating,
                title=_clean_text(title_node.get_text(" ", strip=True)) if title_node else "",
                text=text,
                image_urls=images[:3],
                metadata={"extraction": "html-heuristic"},
            )
        )

    deduped: list[Review] = []
    seen_texts: set[str] = set()
    for review in reviews:
        key = review.text[:120]
        if key in seen_texts:
            continue
        seen_texts.add(key)
        deduped.append(review)

    return deduped[:30]


def _is_boilerplate_review_text(text: str) -> bool:
    normalized = _clean_text(text)
    return any(phrase in normalized for phrase in BOILERPLATE_REVIEW_PHRASES)


def _extract_numeric_rating(text: str) -> float:
    match = re.search(r"(\d+(?:\.\d+)?)", text)
    if not match:
        return 0.0
    return float(match.group(1))


def _extract_brand(brand: Any) -> str:
    if isinstance(brand, dict):
        return _clean_text(brand.get("name", ""))
    return _clean_text(str(brand or ""))


def _clean_text(value: str) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text
