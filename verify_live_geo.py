#!/usr/bin/env python3
"""Live GEO & Technical SEO Endpoint Verifier (zero dependencies).

Inspects /robots.txt, XML sitemaps, /llms.txt AI-readiness endpoints, and HTML
pages for meta robots, meta descriptions, Open Graph tags, and JSON-LD blocks.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from typing import Any
from urllib.parse import urljoin

DEFAULT_BAD_LLMS_PHRASES = [
    "Hello world!",
    "Try another search",
]


def fetch_url(url: str, timeout: int = 12) -> tuple[int, str]:
    """Fetch a URL using urllib and return (status_code, body_or_error)."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "B2B-GEO-Fact-Auditor/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(resp.status), resp.read().decode("utf-8", errors="ignore")
    except Exception as exc:
        return 0, str(exc)


def analyze_llms_txt(body: str, bad_phrases: list[str]) -> dict[str, Any]:
    """Inspect /llms.txt content for unwanted boilerplate or fallback strings."""
    findings: dict[str, int] = {}
    for phrase in bad_phrases:
        count = body.count(phrase)
        if count > 0:
            findings[phrase] = count
    return {
        "length_chars": len(body),
        "line_count": len(body.splitlines()),
        "flagged_phrases": findings,
        "healthy": len(findings) == 0 and len(body.strip()) > 0,
    }


def analyze_html_page(body: str) -> dict[str, Any]:
    """Extract meta robots, meta description, Open Graph, and JSON-LD counts."""
    robots_match = re.search(
        r'<meta[^>]+name=["\']robots["\'][^>]+content=["\']([^"\']+)["\']',
        body,
        re.IGNORECASE,
    )
    desc_match = re.search(
        r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)["\']',
        body,
        re.IGNORECASE,
    )
    og_tags = re.findall(
        r'<meta[^>]+property=["\']og:[^"\']+["\']',
        body,
        re.IGNORECASE,
    )
    json_ld_blocks = re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\']',
        body,
        re.IGNORECASE,
    )
    return {
        "meta_robots": robots_match.group(1) if robots_match else None,
        "meta_description": desc_match.group(1) if desc_match else None,
        "og_tag_count": len(og_tags),
        "json_ld_count": len(json_ld_blocks),
    }


def verify_site(
    base_url: str,
    paths: list[str],
    robots_path: str = "/robots.txt",
    sitemap_path: str = "/sitemap.xml",
    llms_path: str = "/llms.txt",
    bad_llms_phrases: list[str] | None = None,
    timeout: int = 12,
) -> dict[str, Any]:
    """Verify standard technical SEO & GEO endpoints on a live site."""
    normalized_base = base_url.rstrip("/") + "/"
    phrases = bad_llms_phrases if bad_llms_phrases is not None else DEFAULT_BAD_LLMS_PHRASES

    endpoints: list[str] = []
    for p in [robots_path, sitemap_path, llms_path, *paths]:
        if p:
            full = urljoin(normalized_base, p.lstrip("/"))
            if full not in endpoints:
                endpoints.append(full)

    checks: list[dict[str, Any]] = []
    has_failure = False

    for url in endpoints:
        status, body = fetch_url(url, timeout=timeout)
        entry: dict[str, Any] = {"url": url, "status": status}
        if status != 200:
            entry["error"] = body[:200]
            has_failure = True
        elif url.endswith("llms.txt"):
            llms_report = analyze_llms_txt(body, phrases)
            entry["llms_txt"] = llms_report
            if not llms_report["healthy"]:
                has_failure = True
        elif url.endswith(".xml") or url.endswith("robots.txt"):
            entry["preview"] = body.strip()[:220].replace("\n", " ")
        else:
            entry["html"] = analyze_html_page(body)
        checks.append(entry)

    return {
        "base_url": base_url,
        "healthy": not has_failure,
        "checks": checks,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Verify live technical SEO and GEO endpoints (/robots.txt, sitemap, /llms.txt, HTML metadata)."
    )
    parser.add_argument(
        "--base-url",
        required=True,
        help="Target site base URL, e.g. https://example.com",
    )
    parser.add_argument(
        "--paths",
        nargs="*",
        default=["/"],
        help="HTML page paths to inspect (default: /).",
    )
    parser.add_argument(
        "--robots-path",
        default="/robots.txt",
        help="Path to robots.txt (default: /robots.txt).",
    )
    parser.add_argument(
        "--sitemap-path",
        default="/sitemap.xml",
        help="Path to XML sitemap (default: /sitemap.xml).",
    )
    parser.add_argument(
        "--llms-path",
        default="/llms.txt",
        help="Path to llms.txt (default: /llms.txt).",
    )
    parser.add_argument(
        "--bad-llms-phrases",
        nargs="*",
        default=DEFAULT_BAD_LLMS_PHRASES,
        help="Phrases that should not appear in /llms.txt.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=12,
        help="HTTP request timeout in seconds (default: 12).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON output.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = verify_site(
        base_url=args.base_url,
        paths=args.paths,
        robots_path=args.robots_path,
        sitemap_path=args.sitemap_path,
        llms_path=args.llms_path,
        bad_llms_phrases=args.bad_llms_phrases,
        timeout=args.timeout,
    )

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0 if report["healthy"] else 1

    print(f"=== LIVE GEO & SEO VERIFICATION: {report['base_url']} ===")
    for item in report["checks"]:
        print(f"\n[HTTP {item['status']}] {item['url']}")
        if "error" in item:
            print(f"  [ERROR] {item['error']}")
        elif "llms_txt" in item:
            llms = item["llms_txt"]
            print(f"  - Size: {llms['length_chars']} chars ({llms['line_count']} lines)")
            print(f"  - Healthy: {'YES' if llms['healthy'] else 'NO'}")
            for phrase, count in llms["flagged_phrases"].items():
                print(f"  - [WARN] Flagged phrase '{phrase}' found {count} time(s)")
        elif "preview" in item:
            print(f"  - Preview: {item['preview']}")
        elif "html" in item:
            html = item["html"]
            desc_preview = (
                html["meta_description"][:90] + "..."
                if html["meta_description"]
                else "MISSING"
            )
            print(f"  - Meta robots: {html['meta_robots'] or 'N/A'}")
            print(f"  - Meta description: {desc_preview}")
            print(f"  - Open Graph tags: {html['og_tag_count']}")
            print(f"  - JSON-LD blocks: {html['json_ld_count']}")

    return 0 if report["healthy"] else 1


if __name__ == "__main__":
    sys.exit(main())
