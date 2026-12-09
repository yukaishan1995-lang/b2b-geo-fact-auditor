"""Unit tests for geo_fact_auditor and verify_live_geo."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

import geo_fact_auditor
import verify_live_geo


class GeoFactAuditorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.rules_path = ROOT_DIR / "rules.example.json"
        self.clean_sample = ROOT_DIR / "examples" / "sample_clean_guide.md"
        self.violating_sample = ROOT_DIR / "examples" / "sample_violating_draft.md"

    def test_clean_sample_approved(self) -> None:
        summary, exit_code = geo_fact_auditor.audit_targets(
            [str(self.clean_sample)],
            self.rules_path,
            fail_on_warning=True,
        )
        self.assertEqual(exit_code, 0)
        self.assertEqual(summary["status"], "APPROVED")
        self.assertEqual(summary["total_errors"], 0)
        self.assertEqual(summary["total_warnings"], 0)

    def test_violating_sample_rejected(self) -> None:
        summary, exit_code = geo_fact_auditor.audit_targets(
            [str(self.violating_sample)],
            self.rules_path,
            fail_on_warning=False,
        )
        self.assertEqual(exit_code, 1)
        self.assertEqual(summary["status"], "REJECTED")
        file_result = summary["results"][0]
        caught_rules = {v["rule"] for v in file_result["violations"]}
        self.assertIn("R01_PAYMENT_TERMS", caught_rules)
        self.assertIn("R02_EXW_PRICE_LEAK", caught_rules)
        self.assertIn("R03_UNPUBLISHED_SKU", caught_rules)
        self.assertIn("R04_PLACEHOLDER", caught_rules)
        self.assertIn("R05_ABSOLUTE_HYPE", caught_rules)
        self.assertEqual(len(file_result["external_citations"]), 1)
        self.assertEqual(
            file_result["external_citations"][0]["url"],
            "https://competitor-blog.invalid/benchmark-report",
        )

    def test_cli_json_output_mode(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT_DIR / "geo_fact_auditor.py"),
                "--rules",
                str(self.rules_path),
                "--json",
                str(self.clean_sample),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], "APPROVED")
        self.assertEqual(payload["scanned_files"], 1)


class VerifyLiveGeoHelperTests(unittest.TestCase):
    def test_analyze_llms_txt_detects_bad_phrases(self) -> None:
        dirty = "# Site\nHello world!\nFallback: Try another search\n"
        report = verify_live_geo.analyze_llms_txt(
            dirty,
            ["Hello world!", "Try another search"],
        )
        self.assertFalse(report["healthy"])
        self.assertEqual(report["flagged_phrases"]["Hello world!"], 1)
        self.assertEqual(report["flagged_phrases"]["Try another search"], 1)

        clean = "# Verified Catalog\n- Model EX-PRO-2G: 11L dual boiler\n"
        clean_report = verify_live_geo.analyze_llms_txt(
            clean,
            ["Hello world!", "Try another search"],
        )
        self.assertTrue(clean_report["healthy"])
        self.assertEqual(clean_report["flagged_phrases"], {})

    def test_analyze_html_page_extracts_metadata(self) -> None:
        html = """
        <html><head>
          <meta name="robots" content="index, follow">
          <meta name="description" content="Commercial equipment guide">
          <meta property="og:title" content="Guide">
          <meta property="og:type" content="article">
          <script type="application/ld+json">{"@type":"Article"}</script>
        </head></html>
        """
        meta = verify_live_geo.analyze_html_page(html)
        self.assertEqual(meta["meta_robots"], "index, follow")
        self.assertEqual(meta["meta_description"], "Commercial equipment guide")
        self.assertEqual(meta["og_tag_count"], 2)
        self.assertEqual(meta["json_ld_count"], 1)


if __name__ == "__main__":
    unittest.main()
