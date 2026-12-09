#!/usr/bin/env python3
"""B2B GEO Fact Auditor — Zero-dependency content redline & citation scanner.

Scans markdown, HTML, JSON, text, and CSV assets against a configurable JSON
ruleset to prevent internal pricing leaks, unpublished SKUs, placeholder text,
and unverified marketing hype from reaching public SEO/GEO pages.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

SUPPORTED_EXTENSIONS = {".md", ".html", ".htm", ".json", ".txt", ".csv"}
URL_PATTERN = re.compile(r"https?://[^\s\"')>]+", re.IGNORECASE)

FLAG_MAP = {
    "IGNORECASE": re.IGNORECASE,
    "MULTILINE": re.MULTILINE,
    "DOTALL": re.DOTALL,
}


def load_ruleset(rules_path: Path) -> tuple[set[str], list[dict[str, Any]]]:
    """Load allowed domains and compiled regex rules from a JSON rules file."""
    data = json.loads(rules_path.read_text(encoding="utf-8"))
    allowed_domains = {
        d.lower().lstrip("www.") for d in data.get("allowed_domains", []) if isinstance(d, str)
    }

    compiled_rules: list[dict[str, Any]] = []
    for entry in data.get("rules", []):
        flags_val = 0
        for flag_name in entry.get("flags", ["IGNORECASE"]):
            flags_val |= FLAG_MAP.get(str(flag_name).upper(), 0)
        compiled_rules.append(
            {
                "id": str(entry["id"]),
                "pattern": re.compile(str(entry["pattern"]), flags_val),
                "severity": str(entry.get("severity", "error")).lower(),
                "description": str(entry.get("description", "")),
            }
        )
    return allowed_domains, compiled_rules


def _is_allowed_url(url: str, allowed_domains: set[str]) -> bool:
    if not allowed_domains:
        return True
    cleaned = url.rstrip(".,;:!?")
    host = (urlparse(cleaned).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return any(host == d or host.endswith("." + d) for d in allowed_domains)


def scan_file(
    filepath: Path,
    compiled_rules: list[dict[str, Any]],
    allowed_domains: set[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Scan a single file and return (violations, external_citations)."""
    try:
        text = filepath.read_text(encoding="utf-8", errors="ignore")
    except OSError as exc:
        return (
            [
                {
                    "rule": "READ_ERROR",
                    "severity": "error",
                    "line": 0,
                    "match": str(exc),
                    "description": "Could not read file",
                    "context": "",
                }
            ],
            [],
        )

    violations: list[dict[str, Any]] = []
    external_citations: list[dict[str, Any]] = []

    for idx, line in enumerate(text.splitlines(), start=1):
        for rule in compiled_rules:
            for match in rule["pattern"].finditer(line):
                violations.append(
                    {
                        "rule": rule["id"],
                        "severity": rule["severity"],
                        "line": idx,
                        "match": match.group(0),
                        "description": rule["description"],
                        "context": line.strip()[:120],
                    }
                )
        for url_match in URL_PATTERN.finditer(line):
            raw_url = url_match.group(0).rstrip(".,;:!?")
            if not _is_allowed_url(raw_url, allowed_domains):
                external_citations.append(
                    {
                        "line": idx,
                        "url": raw_url,
                        "tag": "[EXTERNAL-AUTHORITY-CITATION]",
                    }
                )

    return violations, external_citations


def collect_target_files(targets: list[str]) -> list[Path]:
    """Expand file and directory targets into a sorted list of scannable files."""
    collected: list[Path] = []
    seen: set[Path] = set()

    for raw in targets:
        path = Path(raw)
        if not path.exists():
            continue
        candidates = (
            [path]
            if path.is_file()
            else sorted(
                f
                for f in path.rglob("*")
                if f.is_file()
                and f.suffix.lower() in SUPPORTED_EXTENSIONS
                and not f.name.endswith("-audit.md")
            )
        )
        for item in candidates:
            resolved = item.resolve()
            if resolved not in seen:
                seen.add(resolved)
                collected.append(item)

    return collected


def audit_targets(
    targets: list[str],
    rules_path: Path,
    fail_on_warning: bool = False,
) -> tuple[dict[str, Any], int]:
    """Run the full audit across targets and return (summary_dict, exit_code)."""
    allowed_domains, compiled_rules = load_ruleset(rules_path)
    files = collect_target_files(targets)

    results: list[dict[str, Any]] = []
    total_errors = 0
    total_warnings = 0

    for filepath in files:
        violations, external_citations = scan_file(filepath, compiled_rules, allowed_domains)
        errors = sum(1 for v in violations if v["severity"] == "error")
        warnings = sum(1 for v in violations if v["severity"] != "error")
        total_errors += errors
        total_warnings += warnings

        rejected = errors > 0 or (fail_on_warning and warnings > 0)
        results.append(
            {
                "file": str(filepath),
                "name": os.path.basename(filepath),
                "status": "REJECTED" if rejected else "APPROVED",
                "error_count": errors,
                "warning_count": warnings,
                "violations": violations,
                "external_citations": external_citations,
            }
        )

    should_fail = total_errors > 0 or (fail_on_warning and total_warnings > 0)
    summary = {
        "scanned_files": len(files),
        "total_errors": total_errors,
        "total_warnings": total_warnings,
        "status": "REJECTED" if should_fail else "APPROVED",
        "results": results,
    }
    return summary, (1 if should_fail else 0)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    default_rules = Path(__file__).resolve().parent / "rules.example.json"
    parser = argparse.ArgumentParser(
        description="Audit B2B drafts and GEO assets against a JSON fact/redline ruleset."
    )
    parser.add_argument(
        "targets",
        nargs="+",
        help="One or more files or directories to scan.",
    )
    parser.add_argument(
        "--rules",
        type=Path,
        default=default_rules,
        help=f"Path to JSON ruleset file (default: {default_rules.name}).",
    )
    parser.add_argument(
        "--fail-on-warning",
        action="store_true",
        help="Exit with code 1 if warning-severity violations are detected.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable JSON output.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.rules.is_file():
        print(f"Rules file not found: {args.rules}", file=sys.stderr)
        return 2

    summary, exit_code = audit_targets(
        args.targets,
        args.rules,
        fail_on_warning=args.fail_on_warning,
    )

    if args.json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return exit_code

    print("=== B2B GEO FACT AUDITOR ===")
    print(
        f"Scanned files: {summary['scanned_files']} | "
        f"Errors: {summary['total_errors']} | Warnings: {summary['total_warnings']} | "
        f"Overall: {summary['status']}"
    )
    for item in summary["results"]:
        print(
            f"  [{item['status']}] {item['name']} "
            f"(errors: {item['error_count']}, warnings: {item['warning_count']}, "
            f"external_links: {len(item['external_citations'])})"
        )
        for v in item["violations"]:
            marker = "ERROR" if v["severity"] == "error" else "WARN"
            print(
                f"    [{marker}] Line {v['line']} [{v['rule']}]: "
                f"'{v['match']}' -> {v['description']}"
            )
        for ext in item["external_citations"][:5]:
            print(f"    [INFO] Line {ext['line']} {ext['tag']}: {ext['url']}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
