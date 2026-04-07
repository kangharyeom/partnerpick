from __future__ import annotations

import argparse
import json
from dataclasses import asdict

from partnerpick_review.pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Analyze product-family reviews and build an original summary review."
    )
    parser.add_argument("input", help="Path to a review JSON file")
    parser.add_argument("--top-n", type=int, default=5, help="How many top reviews to analyze")
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Output format",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    result = run_pipeline(args.input, top_n=args.top_n)

    if args.format == "json":
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
        return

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


if __name__ == "__main__":
    main()
