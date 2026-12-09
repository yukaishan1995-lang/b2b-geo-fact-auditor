# B2B GEO Fact Auditor

A zero-dependency Python 3.9+ CLI toolkit for auditing AI-generated B2B buying guides, product documentation, and live **GEO (Generative Engine Optimization)** endpoints (`/llms.txt`, sitemaps, structured JSON-LD, and meta tags) before publishing.

---

## Why Fact-Ledger GEO Auditing?

When teams scale B2B technical content or `/llms.txt` feeds with LLMs, two failure modes happen repeatedly:
1. **Sensitive Data & Hallucination Leaks**: Internal factory EXW/FOB pricing, payment terms, unpublished prototype SKUs, unresolved `TBC` placeholders, or unverified marketing superlatives slip into public drafts.
2. **Silent Technical GEO Regressions**: WordPress/CMS updates accidentally leave sample posts (`Hello world!`), empty search fallback strings, or missing JSON-LD / Open Graph metadata exposed to AI crawlers.

`b2b-geo-fact-auditor` acts as a fast, deterministic CI/pre-publish gate using only the Python standard library.

---

## Included Tools

| Script | Purpose |
|---|---|
| `geo_fact_auditor.py` | Scans `.md`, `.html`, `.json`, `.txt`, and `.csv` drafts against a JSON redline ruleset and flags non-whitelisted external citations. |
| `verify_live_geo.py` | Checks live `/robots.txt`, XML sitemaps, `/llms.txt` health, meta robots/description, Open Graph tags, and JSON-LD blocks. |
| `rules.example.json` | Customizable ruleset template for internal trade terms, price leaks, unpublished SKUs, placeholders, and hype claims. |

---

## Quick Start

No `pip install` required — Python 3.9+ standard library only.

### 1. Audit a Clean Draft (Exits `0`)
```bash
python geo_fact_auditor.py --rules rules.example.json examples/sample_clean_guide.md
```

### 2. Catch Violations in a Draft (Exits `1`)
```bash
python geo_fact_auditor.py --rules rules.example.json examples/sample_violating_draft.md
```

### 3. Machine-Readable JSON Output (for CI / Agents)
```bash
python geo_fact_auditor.py --rules rules.example.json --json examples/
```

### 4. Verify Live GEO & SEO Endpoints
```bash
python verify_live_geo.py --base-url https://example.com --paths / /blog/
```

### 5. Run Unit Tests
```bash
python -m unittest discover -s tests -v
```

---

## Ruleset Schema (`rules.example.json`)

```json
{
  "allowed_domains": ["example.com", "schema.org"],
  "rules": [
    {
      "id": "R01_PAYMENT_TERMS",
      "pattern": "\\b30%\\s*(?:down\\s*payment|deposit)\\b",
      "flags": ["IGNORECASE"],
      "severity": "error",
      "description": "Internal wholesale payment terms must not be disclosed."
    }
  ]
}
```

- `severity`: `"error"` triggers exit code `1` by default; `"warning"` triggers exit code `1` only when `--fail-on-warning` is passed.
- `allowed_domains`: Any HTTP/HTTPS URL outside this allowlist is surfaced as `[EXTERNAL-AUTHORITY-CITATION]` for manual verification.

---

## GitHub Actions CI Example

```yaml
name: GEO Fact Audit
on: [pull_request]
jobs:
  audit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: python -m unittest discover -s tests -v
      - run: python geo_fact_auditor.py --rules rules.example.json docs/
```

---

## Roadmap: xAI / Grok Integration

1. **Grok API Semantic Spec-Verification**: Pair deterministic regex redline checks with a second-stage **Grok API** pass (structured JSON outputs) that compares draft product specs (wattage, voltage, dimensions, certifications) directly against a single-source-of-truth JSON/Markdown fact ledger.
2. **Grok Build Test & Rule Expansion**: Use Grok Build to auto-generate domain-specific rulesets and regression fixtures from historical catalog errata.

---

## License

Released under the [MIT License](./LICENSE).
