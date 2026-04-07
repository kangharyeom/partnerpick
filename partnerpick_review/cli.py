from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from partnerpick_review.exporters import export_markdown_bundle
from partnerpick_review.pipeline import run_pipeline
from partnerpick_review.url_ingest import FetchBlockedError, ProductPage, fetch_html, parse_product_page


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analyze product-family reviews and build an original summary review."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    json_parser = subparsers.add_parser("json", help="Analyze a review JSON file")
    json_parser.add_argument("input", help="Path to a review JSON file")
    json_parser.add_argument("--top-n", type=int, default=5, help="How many top reviews to analyze")
    json_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format",
    )

    url_parser = subparsers.add_parser("url", help="Fetch a product URL, extract reviews, and export markdown files")
    url_parser.add_argument("input", help="Product URL")
    url_parser.add_argument("--top-n", type=int, default=5, help="How many top reviews to analyze")
    url_parser.add_argument("--output-dir", default="outputs", help="Base directory for generated markdown bundle")
    url_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format",
    )

    html_parser = subparsers.add_parser("html", help="Analyze a saved product HTML file and export markdown files")
    html_parser.add_argument("input", help="Path to saved product HTML file")
    html_parser.add_argument("--source-url", required=True, help="Original product URL")
    html_parser.add_argument("--top-n", type=int, default=5, help="How many top reviews to analyze")
    html_parser.add_argument("--output-dir", default="outputs", help="Base directory for generated markdown bundle")
    html_parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format",
    )
    return parser


def _print_text_result(result) -> None:
    print(result.synthesized_review)
    print()
    print("상위 키워드:", ", ".join(f"{keyword}({count})" for keyword, count in result.top_keywords[:8]))
    print("선별 리뷰 ID:", ", ".join(result.selected_review_ids))
    print()
    print("[블로그 제목]")
    print(result.content_bundle["blog"]["title"])
    print()
    print("[SNS 캡션]")
    print(result.content_bundle["sns"]["caption"])
    print()
    print("[유튜브 훅]")
    print(result.content_bundle["youtube"]["hook"])
    print()
    print("[쇼츠 TTS]")
    print(result.content_bundle["shorts_tts"]["tts_script"])
    print()
    print("[설명란]")
    print(result.content_bundle["description"]["text"])


def main() -> None:
    args = build_parser().parse_args()

    if args.command == "json":
        result = run_pipeline(args.input, top_n=args.top_n)
        if args.format == "json":
            print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
            return
        _print_text_result(result)
        return

    if args.command == "html":
        html = Path(args.input).read_text(encoding="utf-8")
        source_url = args.source_url
    else:
        source_url = args.input
        try:
            html = fetch_html(args.input)
        except FetchBlockedError as exc:
            raise SystemExit(
                f"Blocked by remote site ({exc.status_code}) for {exc.url}. "
                "Use `html` command with a browser-saved page source to continue."
            )

    product = parse_product_page(source_url, html)
    if not product.reviews:
        raise ValueError("No reviews could be extracted from this URL.")

    temp_product = ProductPage(
        url=product.url,
        product_name=product.product_name,
        title=product.title,
        description=product.description,
        brand=product.brand,
        price=product.price,
        currency=product.currency,
        image_urls=product.image_urls,
        rating_value=product.rating_value,
        review_count=product.review_count,
        reviews=product.reviews,
        extraction_notes=product.extraction_notes,
    )
    from tempfile import NamedTemporaryFile

    with NamedTemporaryFile("w+", encoding="utf-8", suffix=".json", delete=True) as handle:
        json.dump([asdict(review) for review in temp_product.reviews], handle, ensure_ascii=False, indent=2)
        handle.flush()
        result = run_pipeline(handle.name, top_n=args.top_n)

    output_dir = export_markdown_bundle(args.output_dir, product, result)

    if args.format == "json":
        payload = {
            "product_name": product.product_name,
            "output_dir": str(output_dir),
            "result": asdict(result),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    print(f"상품명: {product.product_name}")
    print(f"출력 디렉터리: {output_dir}")
    print(f"추출 메모: {', '.join(product.extraction_notes)}")
    print()
    _print_text_result(result)


if __name__ == "__main__":
    main()
