from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from partnerpick_review.models import Review


@dataclass(slots=True)
class AdapterResult:
    product_name: str = ""
    description: str = ""
    brand: str = ""
    price: str = ""
    currency: str = ""
    image_urls: list[str] | None = None
    rating_value: str = ""
    review_count: str = ""
    reviews: list[Review] | None = None
    notes: list[str] | None = None


class DomainAdapter:
    domains: tuple[str, ...] = ()

    def matches(self, url: str) -> bool:
        hostname = urlparse(url).netloc.lower()
        return any(hostname == domain or hostname.endswith(f".{domain}") for domain in self.domains)

    def extract(self, url: str, soup: BeautifulSoup, fetch_html: callable) -> AdapterResult | None:
        raise NotImplementedError


class AmazonAdapter(DomainAdapter):
    domains = ("amazon.com",)

    def extract(self, url: str, soup: BeautifulSoup, fetch_html: callable) -> AdapterResult | None:
        title = _text(soup.select_one("#productTitle")) or _text(soup.find("title"))
        price = (
            _text(soup.select_one(".a-price .a-offscreen"))
            or _text(soup.select_one("#corePriceDisplay_desktop_feature_div .a-offscreen"))
        )
        brand = _text(soup.select_one("#bylineInfo"))
        rating_value = _text(soup.select_one("#acrPopover [class*=a-size-base]"))
        review_count = _text(soup.select_one("#acrCustomerReviewText"))
        image = soup.select_one("#landingImage")
        image_urls = [image.get("src")] if image and image.get("src") else []
        about_items = [node.get_text(" ", strip=True) for node in soup.select("#feature-bullets li")]
        description = " ".join(item for item in about_items if item)

        reviews = self._extract_reviews_from_page(url, soup, title)
        notes = ["amazon-adapter-used"]
        if not reviews:
            asin = _extract_amazon_asin(url)
            if asin:
                review_url = f"https://www.amazon.com/product-reviews/{asin}?reviewerType=all_reviews"
                try:
                    review_soup = BeautifulSoup(fetch_html(review_url), "html.parser")
                    reviews = self._extract_reviews_from_page(review_url, review_soup, title)
                    if reviews:
                        notes.append("amazon-review-page-used")
                except Exception:
                    notes.append("amazon-review-page-fetch-failed")

        return AdapterResult(
            product_name=title,
            description=description,
            brand=brand,
            price=price,
            image_urls=image_urls,
            rating_value=rating_value,
            review_count=review_count,
            reviews=reviews,
            notes=notes,
        )

    def _extract_reviews_from_page(self, source_url: str, soup: BeautifulSoup, product_name: str) -> list[Review]:
        reviews: list[Review] = []
        nodes = soup.select('[data-hook="review"]')
        for index, node in enumerate(nodes, start=1):
            body = _text(node.select_one('[data-hook="review-body"]'))
            if not body:
                continue
            title = _text(node.select_one('[data-hook="review-title"]'))
            rating = _extract_numeric(_text(node.select_one('[data-hook="review-star-rating"], [data-hook="cmps-review-star-rating"]')))
            author = _text(node.select_one(".a-profile-name")) or f"amazon-author-{index}"
            images = [img.get("src", "") for img in node.select("img") if img.get("src")]
            review_id = node.get("id", f"amazon-review-{index}")
            reviews.append(
                Review(
                    source=source_url,
                    product_name=product_name,
                    review_id=review_id,
                    author_id=author,
                    rating=rating,
                    title=title,
                    text=body,
                    image_urls=images[:3],
                    metadata={"extraction": "amazon-adapter"},
                )
            )
        return reviews[:30]


class CoupangAdapter(DomainAdapter):
    domains = ("coupang.com",)

    def extract(self, url: str, soup: BeautifulSoup, fetch_html: callable) -> AdapterResult | None:
        title = _text(soup.select_one("h1"))
        price = _text(soup.select_one(".total-price strong, .price-value"))
        seller = _text(soup.find(string=re.compile("판매자")).parent if soup.find(string=re.compile("판매자")) else None)
        detail_items = [node.get_text(" ", strip=True) for node in soup.select("div.prod-description li, .prod-attr-item")]
        description = " ".join(item for item in detail_items[:8] if item)
        image_urls = [img.get("src", "") for img in soup.select("img.prod-image__detail") if img.get("src")]
        if not image_urls:
            hero = soup.find("img", alt=re.compile("Product image", re.I))
            if hero and hero.get("src"):
                image_urls = [hero.get("src")]

        rating_value = _text(soup.select_one(".rating-star-num"))
        review_count = _text(soup.select_one(".count"))
        reviews = self._extract_reviews_from_page(url, soup, title)
        notes = ["coupang-adapter-used"]

        return AdapterResult(
            product_name=title,
            description=description,
            brand=seller,
            price=price,
            image_urls=image_urls,
            rating_value=rating_value,
            review_count=review_count,
            reviews=reviews,
            notes=notes,
        )

    def _extract_reviews_from_page(self, source_url: str, soup: BeautifulSoup, product_name: str) -> list[Review]:
        reviews: list[Review] = []
        nodes = soup.select(".sdp-review__article__list__review, .review__article")
        for index, node in enumerate(nodes, start=1):
            body = _text(node.select_one(".sdp-review__article__list__review__content, .review__article__content"))
            if not body:
                continue
            title = _text(node.select_one(".sdp-review__article__list__headline"))
            author = _text(node.select_one(".sdp-review__article__list__info__user__name")) or f"coupang-author-{index}"
            rating = _extract_numeric(node.get("data-rating", ""))
            images = [img.get("src", "") for img in node.select("img") if img.get("src")]
            reviews.append(
                Review(
                    source=source_url,
                    product_name=product_name,
                    review_id=f"coupang-review-{index}",
                    author_id=author,
                    rating=rating,
                    title=title,
                    text=body,
                    image_urls=images[:3],
                    metadata={"extraction": "coupang-adapter"},
                )
            )
        return reviews[:30]


class AliExpressAdapter(DomainAdapter):
    domains = ("aliexpress.com",)

    def extract(self, url: str, soup: BeautifulSoup, fetch_html: callable) -> AdapterResult | None:
        title = _text(soup.select_one("h1"))
        price = _text(soup.select_one("[class*=price--currentPriceText], .product-price-current"))
        rating_value = _text(soup.select_one("[class*=overview--rating], [class*=star-rating]"))
        review_count = _text(soup.select_one("[class*=overview--wrap]"))
        meta = soup.select_one('meta[name="description"]')
        description = meta.get("content", "") if meta else ""
        image_urls = [img.get("src", "") for img in soup.select("img") if img.get("src")][:5]

        reviews = self._extract_reviews_from_scripts(url, soup, title)
        notes = ["aliexpress-adapter-used"]
        return AdapterResult(
            product_name=title,
            description=description,
            price=price,
            image_urls=image_urls,
            rating_value=rating_value,
            review_count=review_count,
            reviews=reviews,
            notes=notes,
        )

    def _extract_reviews_from_scripts(self, source_url: str, soup: BeautifulSoup, product_name: str) -> list[Review]:
        reviews: list[Review] = []
        for script in soup.find_all("script"):
            raw = script.string or script.get_text()
            if not raw or "review" not in raw.lower():
                continue
            for match in re.finditer(r'"reviewerName":"(?P<author>[^"]+)".+?"comment":"(?P<body>[^"]+)"', raw):
                author = match.group("author")
                body = re.sub(r"\\u003c.*?\\u003e", " ", match.group("body"))
                body = body.replace("\\n", " ").replace("\\\"", '"')
                if len(body) < 30:
                    continue
                reviews.append(
                    Review(
                        source=source_url,
                        product_name=product_name,
                        review_id=f"aliexpress-review-{len(reviews)+1}",
                        author_id=author,
                        rating=0.0,
                        title="",
                        text=body,
                        image_urls=[],
                        metadata={"extraction": "aliexpress-script"},
                    )
                )
                if len(reviews) >= 30:
                    return reviews
        return reviews


class NaverAdapter(DomainAdapter):
    domains = ("shopping.naver.com", "m.shopping.naver.com")

    def extract(self, url: str, soup: BeautifulSoup, fetch_html: callable) -> AdapterResult | None:
        title = _text(soup.select_one("h1")) or _text(soup.find("title"))
        meta = soup.select_one('meta[name="description"]')
        description = meta.get("content", "") if meta else ""
        image = soup.select_one('meta[property="og:image"]')
        image_urls = [image.get("content")] if image and image.get("content") else []

        reviews = self._extract_reviews_from_page(url, soup, title)
        notes = ["naver-adapter-used"]

        if not reviews:
            review_links = []
            for anchor in soup.find_all("a", href=True):
                href = anchor["href"]
                if "/review" in href:
                    review_links.append(urljoin(url, href))
            for review_url in review_links[:2]:
                try:
                    review_soup = BeautifulSoup(fetch_html(review_url), "html.parser")
                    reviews = self._extract_reviews_from_page(review_url, review_soup, title)
                    if reviews:
                        notes.append("naver-review-popup-used")
                        break
                except Exception:
                    continue

        rating_value, review_count = self._extract_rating_summary(soup)
        return AdapterResult(
            product_name=title,
            description=description,
            image_urls=image_urls,
            rating_value=rating_value,
            review_count=review_count,
            reviews=reviews,
            notes=notes,
        )

    def _extract_reviews_from_page(self, source_url: str, soup: BeautifulSoup, product_name: str) -> list[Review]:
        reviews: list[Review] = []
        text_blocks = [block.get_text("\n", strip=True) for block in soup.select("li, div")]
        for index, block in enumerate(text_blocks, start=1):
            if len(block) < 50 or "리뷰" not in block:
                continue
            lines = [line.strip() for line in block.splitlines() if line.strip()]
            body_candidates = [line for line in lines if len(line) >= 20 and "리뷰" not in line[:4]]
            if not body_candidates:
                continue
            body = body_candidates[-1]
            reviews.append(
                Review(
                    source=source_url,
                    product_name=product_name,
                    review_id=f"naver-review-{index}",
                    author_id=f"naver-author-{index}",
                    rating=0.0,
                    title=body_candidates[0][:60],
                    text=body,
                    image_urls=[],
                    metadata={"extraction": "naver-adapter"},
                )
            )
            if len(reviews) >= 30:
                break
        return _dedupe_reviews(reviews)

    def _extract_rating_summary(self, soup: BeautifulSoup) -> tuple[str, str]:
        text = soup.get_text("\n", strip=True)
        rating_match = re.search(r"평점\s*([0-9.]+)", text)
        count_match = re.search(r"리뷰\s*([0-9,]+)", text)
        return (rating_match.group(1) if rating_match else "", count_match.group(1) if count_match else "")


def get_domain_adapter(url: str) -> DomainAdapter | None:
    adapters: list[DomainAdapter] = [
        AmazonAdapter(),
        CoupangAdapter(),
        AliExpressAdapter(),
        NaverAdapter(),
    ]
    for adapter in adapters:
        if adapter.matches(url):
            return adapter
    return None


def _dedupe_reviews(reviews: list[Review]) -> list[Review]:
    seen: set[str] = set()
    deduped: list[Review] = []
    for review in reviews:
        key = review.text[:120]
        if key in seen:
            continue
        seen.add(key)
        deduped.append(review)
    return deduped[:30]


def _extract_numeric(text: str) -> float:
    match = re.search(r"(\d+(?:\.\d+)?)", text or "")
    return float(match.group(1)) if match else 0.0


def _text(node: Any) -> str:
    if node is None:
        return ""
    if hasattr(node, "get_text"):
        return node.get_text(" ", strip=True)
    return str(node).strip()


def _extract_amazon_asin(url: str) -> str:
    match = re.search(r"/(?:dp|gp/product|product-reviews)/([A-Z0-9]{10})", url)
    return match.group(1) if match else ""
